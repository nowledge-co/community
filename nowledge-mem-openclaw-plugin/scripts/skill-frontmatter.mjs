const SKILL_NAME_PATTERN = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

// Strict Agent Skills parsers (Antigravity, Magpie, ...) reject a SKILL.md that
// does not open with a YAML frontmatter block holding a name and description.
// Returns the parsed name; throws an Error describing the first violation.
export function assertSkillFrontmatter(relPath, text) {
  const match = /^---\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/.exec(text);
  if (!match) {
    throw new Error(`${relPath} must start with a YAML frontmatter block (--- ... ---) containing name and description`);
  }
  const lines = match[1].split(/\r?\n/);
  const field = (key) => {
    const index = lines.findIndex((line) => line.startsWith(`${key}:`));
    if (index === -1) return "";
    let value = lines[index].slice(key.length + 1).trim();
    if (/^[>|][+-]?$/.test(value)) {
      value = "";
      for (let i = index + 1; i < lines.length && /^[ \t]/.test(lines[i]); i += 1) {
        value += ` ${lines[i].trim()}`;
      }
    }
    return value.replace(/^(["'])(.*)\1$/, "$2").trim();
  };
  const name = field("name");
  if (!name) {
    throw new Error(`${relPath} frontmatter must include a non-empty name`);
  }
  if (!SKILL_NAME_PATTERN.test(name)) {
    throw new Error(`${relPath} frontmatter name "${name}" must be lowercase letters, digits and single hyphens`);
  }
  if (!field("description")) {
    throw new Error(`${relPath} frontmatter must include a non-empty description`);
  }
  return name;
}
