import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { assertSkillFrontmatter } from "../scripts/skill-frontmatter.mjs";

const SKILLS = ["SKILL.md", "skills/memory-guide/SKILL.md"];

async function read(relPath) {
	return readFile(new URL(`../${relPath}`, import.meta.url), "utf8");
}

test("shipped SKILL.md files carry valid, distinct frontmatter", async () => {
	const names = [];
	for (const relPath of SKILLS) {
		names.push(assertSkillFrontmatter(relPath, await read(relPath)));
	}
	assert.equal(new Set(names).size, names.length);
	assert.equal(names[0], "nowledge-mem-openclaw-plugin");
});

test("rejects a SKILL.md without frontmatter (community#1227)", () => {
	assert.throws(
		() => assertSkillFrontmatter("SKILL.md", "# Nowledge Mem for OpenClaw\n\nBody\n"),
		/must start with a YAML frontmatter/,
	);
});

test("rejects missing or invalid name and description", () => {
	assert.throws(() => assertSkillFrontmatter("S", "---\ndescription: x\n---\n"), /non-empty name/);
	assert.throws(() => assertSkillFrontmatter("S", "---\nname: Bad_Name\ndescription: x\n---\n"), /lowercase/);
	assert.throws(() => assertSkillFrontmatter("S", "---\nname: ok-name\n---\n"), /non-empty description/);
	assert.throws(() => assertSkillFrontmatter("S", "---\nname: ok-name\ndescription:\n---\n"), /non-empty description/);
});

test("accepts folded block descriptions", () => {
	assert.equal(
		assertSkillFrontmatter("S", "---\nname: ok-name\ndescription: >\n  line one\n  line two\n---\nBody\n"),
		"ok-name",
	);
});
