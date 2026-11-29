import { NowledgeMemClient } from "./client.js";
import { createCliRegistrar } from "./commands/cli.js";
import {
	createForgetCommand,
	createRecallCommand,
	createRememberCommand,
} from "./commands/slash.js";
import { isDefaultApiUrl, parseConfig } from "./config.js";
import {
	NOWLEDGE_MEM_CONTEXT_ENGINE_ID,
	NOWLEDGE_MEM_CONTEXT_ENGINE_IDS,
} from "./context-engine-ids.js";
import { createNowledgeMemContextEngineFactory } from "./context-engine.js";
import { createNowledgeMemCorpusSupplement } from "./corpus-supplement.js";
import { closeLocalBridgeSession } from "./hooks/agent-bridge-notices.mjs";
import { createBridgeStartupHint } from "./hooks/agent-bridge-startup.mjs";
import { buildBehavioralHook } from "./hooks/behavioral.js";
import {
	isCronCaptureSessionKey,
	isInternalCaptureSessionKey,
} from "./hooks/capture.js";
import {
	buildAgentEndCaptureHandler,
	buildBeforeResetCaptureHandler,
	registerSessionEndConversation,
	registerSessionStartConversation,
} from "./hooks/capture.js";
import { buildRecallHandler } from "./hooks/recall.js";
import { resolveRegistrationMode } from "./register-mode.js";
import { resolveThreadSyncTimeoutMs } from "./thread-sync-timeout.js";
import { createConnectionsTool } from "./tools/connections.js";
import { createContextTool } from "./tools/context.js";
import { createForgetTool } from "./tools/forget.js";
import { createMemoryGetTool } from "./tools/memory-get.js";
import { createMemorySearchTool } from "./tools/memory-search.js";
import { createSaveTool } from "./tools/save.js";
import { createStatusTool } from "./tools/status.js";
import { createThreadFetchTool } from "./tools/thread-fetch.js";
import { createThreadSearchTool } from "./tools/thread-search.js";
import { createTimelineTool } from "./tools/timeline.js";

export default {
	id: "openclaw-nowledge-mem",
	name: "Nowledge Mem",
	description:
		"Local-first knowledge graph memory for AI agents — cross-AI continuity, powered by Nowledge Mem",
	kind: ["memory", "context-engine"],

	register(api) {
		const logger = api.logger;
		if (api.registrationMode === "cli-metadata") {
			// This host mode deliberately provides no runtime.system. Register
			// commands without touching runtime or activating any gateway hooks.
			api.registerCli(({ program }) => {
				const cfg = parseConfig(api.pluginConfig, logger);
				const http = new NowledgeMemClient(logger, undefined, cfg);
				return createCliRegistrar({
					checkHealth: async () => Boolean(await http.apiJson("GET", "/health", undefined, 5000)),
					search: async (query, limit) => {
						const qs = new URLSearchParams({ q: query, limit: String(Math.max(1, Math.min(100, limit))) });
						const data = await http.apiJson("GET", `/memories/search?${qs}`);
						return (data.memories ?? []).map((m) => ({
							title: m.title, content: String(m.content ?? ""), score: Number(m.confidence ?? m.metadata?.similarity_score ?? 0),
						}));
					},
				}, logger)({ program });
			}, { descriptors: [{ name: "nowledge-mem", description: "Nowledge Mem knowledge base commands", hasSubcommands: true }] });
			return;
		}
		const cfg = parseConfig(api.pluginConfig, logger);
		const client = new NowledgeMemClient(logger, api.runtime.system, {
			apiUrl: cfg.apiUrl,
			apiKey: cfg.apiKey,
			space: cfg.space,
			threadSyncTimeoutMs: resolveThreadSyncTimeoutMs(
				process.env.NMEM_SYNC_TIMEOUT_MS,
			),
		});

		const { memorySlot, memorySlotSelected } = resolveRegistrationMode({
			pluginId: api.id,
			configuredMemorySlot: api.config?.plugins?.slots?.memory,
		});

		// Only the active memory slot should provide the OpenClaw-compatible
		// memory_search / memory_get pair. When memory-core owns the slot, this
		// plugin can still stay loaded for corpus supplement, thread sync, and
		// native Nowledge Mem tools without shadowing memory-core's tools.
		if (memorySlotSelected) {
			api.registerTool(createMemorySearchTool(client, logger));
			api.registerTool(createMemoryGetTool(client, logger));
		}

		// Nowledge Mem native tools (our differentiators)
		api.registerTool(createSaveTool(client, logger));
		api.registerTool(createContextTool(client, logger));
		api.registerTool(createConnectionsTool(client, logger));
		api.registerTool(createTimelineTool(client, logger));
		api.registerTool(createForgetTool(client, logger));

		// Thread tools (progressive conversation retrieval)
		api.registerTool(createThreadSearchTool(client, logger));
		api.registerTool(createThreadFetchTool(client, logger));

		// Diagnostics — pass runtime config so the status tool can detect:
		//   - plugins.allow missing or not including this plugin
		//   - memory/context-engine slot routing for capture and recall
		const contextEngineSlot = api.config?.plugins?.slots?.contextEngine;
		const pluginsAllow = api.config?.plugins?.allow;
		const pluginEntry = api.config?.plugins?.entries?.[api.id];
		const toolsProfile = api.config?.tools?.profile;
		const toolsAllow = api.config?.tools?.allow;
		const toolsAlsoAllow = api.config?.tools?.alsoAllow;
		const allowConversationAccess =
			pluginEntry?.hooks?.allowConversationAccess === true;
		let contextEngineRegistered = false;
		let contextEngineRegistrationError = null;
		let corpusSupplementActive = false;
		let corpusSupplementRegistrationError = null;

		// --- Context Engine registration ---
		// When the user sets `plugins.slots.contextEngine: "nowledge-mem"` —
		// or OpenClaw auto-selects the plugin id compatibility alias
		// `openclaw-nowledge-mem` during install — this CE takes over prompt
		// assembly from the hooks below (assemble replaces behavioral + recall
		// prompt injection). Capture hooks remain enabled as a reliability
		// backstop because thread sync is idempotent. When the CE slot points
		// elsewhere, hooks continue working as before.
		try {
			const contextEngineFactory = createNowledgeMemContextEngineFactory(
				client,
				cfg,
				logger,
				{
					isCorpusSupplementActive: () => corpusSupplementActive,
				},
			);
			for (const contextEngineId of NOWLEDGE_MEM_CONTEXT_ENGINE_IDS) {
				api.registerContextEngine(contextEngineId, contextEngineFactory);
			}
			contextEngineRegistered = true;
		} catch (err) {
			// OpenClaw < CE support — degrade gracefully to hooks-only mode
			contextEngineRegistrationError = String(err);
			logger.debug?.(
				`nowledge-mem: context engine registration unavailable (${err}), using hooks`,
			);
		}

		// --- Corpus Supplement (when memory-core is the memory slot) ---
		// Makes Nowledge Mem's knowledge graph searchable through memory-core's
		// recall pipeline and dreaming promotion. Memories participate in
		// temporal decay scoring and short-term-to-long-term promotion.
		if (cfg.corpusSupplement) {
			try {
				api.registerMemoryCorpusSupplement(
					createNowledgeMemCorpusSupplement(client, cfg, logger),
				);
				corpusSupplementActive = true;
				logger.info(
					"nowledge-mem: registered as MemoryCorpusSupplement for memory-core recall",
				);
			} catch (err) {
				// OpenClaw < corpus supplement support — fall back to normal recall
				corpusSupplementRegistrationError = String(err);
				logger.info?.(
					`nowledge-mem: corpus supplement unavailable, falling back to normal recall (${err})`,
				);
			}
		}

		api.registerTool(
			createStatusTool(client, logger, cfg, {
				memorySlot,
				contextEngineSlot,
				contextEngineIds: NOWLEDGE_MEM_CONTEXT_ENGINE_IDS,
				pluginsAllow,
				toolsProfile,
				toolsAllow,
				toolsAlsoAllow,
				allowConversationAccess,
				contextEngineRegistered,
				contextEngineRegistrationError,
				corpusSupplementActive,
				corpusSupplementRegistrationError,
			}),
		);

		// --- Hooks ---
		// Behavioral + recall hooks defer to the active CE to avoid duplicate
		// prompt injection. Capture hooks remain enabled as a backstop because
		// thread append/create is tail-synced and idempotent.

		// Always-on: behavioral guidance so the agent proactively saves and searches.
		// Fires every turn via before_prompt_build — ~50 tokens, negligible cost.
		// When sessionContext is on, guidance adjusts to avoid redundant searches.
		api.on("before_prompt_build", buildBehavioralHook(logger, cfg));
		{
			const bridgeHint = createBridgeStartupHint("openclaw");
			api.on("session_end", (event, ctx) => {
				const session = event?.sessionId || ctx?.sessionId;
				closeLocalBridgeSession("openclaw", session);
				bridgeHint.forget(session);
			});
			api.on("before_prompt_build", (_event, ctx) => {
				const key = ctx?.sessionKey;
				if (
					!key ||
					ctx.trigger === "heartbeat" ||
					isCronCaptureSessionKey(key) ||
					isInternalCaptureSessionKey(key)
				)
					return;
				const hint = bridgeHint(ctx.sessionId);
				if (hint) return { prependContext: hint };
			});
		}

		// Session context: inject Working Memory + recalled memories at prompt time.
		if (cfg.sessionContext) {
			api.on(
				"before_prompt_build",
				buildRecallHandler(client, cfg, logger, {
					skipSearchRecall: corpusSupplementActive,
				}),
			);
		}

		// Session digest: capture threads + LLM distillation at lifecycle events.
		if (cfg.sessionDigest) {
			const threadCaptureHandler = buildBeforeResetCaptureHandler(
				client,
				cfg,
				logger,
			);
			api.on("session_start", registerSessionStartConversation);
			api.on("session_end", registerSessionEndConversation);
			api.on("agent_end", buildAgentEndCaptureHandler(client, cfg, logger));
			api.on("after_compaction", (event, ctx) =>
				threadCaptureHandler({ ...event, reason: "compaction" }, ctx),
			);
			api.on("before_reset", threadCaptureHandler);
		}

		// Slash commands
		api.registerCommand(createRememberCommand(client, logger));
		api.registerCommand(createRecallCommand(client, logger));
		api.registerCommand(createForgetCommand(client, logger));

		// CLI subcommands
		api.registerCli(createCliRegistrar(client, logger), {
			commands: ["nowledge-mem"],
		});

		const remoteMode = !isDefaultApiUrl(cfg.apiUrl);
		logger.info(
			`nowledge-mem: initialized (memorySlotSelected=${memorySlotSelected}, context=${cfg.sessionContext}, digest=${cfg.sessionDigest}, corpusConfigured=${cfg.corpusSupplement}, corpusActive=${corpusSupplementActive}, mode=${remoteMode ? `remote → ${cfg.apiUrl}` : "local"}, contextEngineIds=${NOWLEDGE_MEM_CONTEXT_ENGINE_ID}|${api.id})`,
		);
	},
};
