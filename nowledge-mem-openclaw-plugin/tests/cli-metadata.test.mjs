import assert from "node:assert/strict";
import test from "node:test";
import plugin from "../src/index.js";

test("CLI metadata discovery registers the subcommand without reading host runtime", () => {
	let names;
	plugin.register({
		registrationMode: "cli-metadata",
		get runtime() { throw new Error("unavailable in cli-metadata"); },
		registerCli(registrar, { descriptors }) {
			assert.equal(typeof registrar, "function");
			names = descriptors.map((item) => item.name);
		},
	});
	assert.deepEqual(names, ["nowledge-mem"]);
});
