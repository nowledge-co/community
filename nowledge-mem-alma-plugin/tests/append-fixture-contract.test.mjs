import assert from "node:assert/strict";
import test from "node:test";
import { fixture } from "./sync-fixture.mjs";

// The append API deduplicates stable IDs; it is not a message-revision API.
// Keep this double honest before using it to qualify streaming-tail recovery.
test("append fixture: replaying a changed stable ID preserves the saved snapshot", async (t) => {
	const state = await fixture(t);
	const post = async (path, body) => {
		const response = await fetch(`${state.apiUrl}${path}`, {
			method: "POST",
			headers: { "content-type": "application/json" },
			body: JSON.stringify(body),
		});
		assert.equal(response.status, 200);
		return response.json();
	};
	const original = [
		{ role: "user", content: "question", external_id: "user-1" },
		{ role: "assistant", content: "progress", external_id: "assistant-1" },
	];
	await post("/threads", { thread_id: "synthetic-thread", messages: original });
	const revised = { ...original[1], content: "progress\nfinal answer" };
	const ack = await post("/threads/synthetic-thread/append", {
		messages: [revised], deduplicate: true, idempotency_key: "changed-id",
	});
	assert.equal(ack.messages_added, 0, "a stable ID replay must not simulate a revision by adding a row");
	assert.equal(ack.total_messages, 2);
	assert.deepEqual(state.remote.get("synthetic-thread"), original);
	const next = { role: "user", content: "question", external_id: "user-2" };
	const mixed = await post("/threads/synthetic-thread/append", {
		messages: [revised, next, next], deduplicate: true, idempotency_key: "mixed-replay",
	});
	assert.equal(mixed.messages_added, 1, "different IDs with equal text remain distinct, repeated IDs do not");
	assert.equal(mixed.total_messages, 3);
	assert.deepEqual(state.remote.get("synthetic-thread"), [...original, next]);
	const unconditional = await post("/threads/synthetic-thread/append", {
		messages: [revised], deduplicate: false, idempotency_key: "unconditional",
	});
	assert.equal(unconditional.messages_added, 1, "explicit unconditional append keeps its existing behavior");
	assert.deepEqual(state.remote.get("synthetic-thread"), [...original, next, revised]);
	const repeated = await post("/threads/synthetic-thread/append", {
		messages: [original[0]], deduplicate: false, idempotency_key: "unconditional-identical",
	});
	assert.equal(repeated.messages_added, 1, "unconditional append also retains identical stable IDs");
	assert.deepEqual(state.remote.get("synthetic-thread"), [...original, next, revised, original[0]]);
});
