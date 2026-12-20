/**
 * JSONC (JSON with comments & trailing commas) parser for Bedrock addon files.
 * Preserves quoted strings accurately so URLs and escapes are untouched.
 */

export function stripJsonc(text) {
  let src = text.startsWith("\uFEFF") ? text.slice(1) : text;
  let out = "";
  let inStr = false;
  let esc = false;

  for (let i = 0; i < src.length; i++) {
    const ch = src[i];
    const nxt = i + 1 < src.length ? src[i + 1] : "";

    if (inStr) {
      out += ch;
      if (esc) esc = false;
      else if (ch === "\\") esc = true;
      else if (ch === '"') inStr = false;
      continue;
    }

    if (ch === '"') {
      inStr = true;
      out += ch;
    } else if (ch === "/" && nxt === "/") {
      i += 1;
      while (i + 1 < src.length && src[i + 1] !== "\n" && src[i + 1] !== "\r") {
        i += 1;
      }
    } else if (ch === "/" && nxt === "*") {
      i += 1;
      while (i + 2 < src.length && !(src[i + 1] === "*" && src[i + 2] === "/")) {
        if (src[i + 1] === "\n") out += "\n";
        i += 1;
      }
      i += 2;
    } else {
      out += ch;
    }
  }

  // Second pass: remove trailing commas before '}' or ']' outside strings.
  let result = "";
  inStr = false;
  esc = false;
  for (let i = 0; i < out.length; i++) {
    const ch = out[i];
    if (inStr) {
      result += ch;
      if (esc) esc = false;
      else if (ch === "\\") esc = true;
      else if (ch === '"') inStr = false;
      continue;
    }
    if (ch === '"') {
      inStr = true;
      result += ch;
    } else if (ch === ",") {
      let j = i + 1;
      while (j < out.length && (out[j] === " " || out[j] === "\t" || out[j] === "\r" || out[j] === "\n")) {
        j += 1;
      }
      if (j < out.length && (out[j] === "}" || out[j] === "]")) {
        continue;
      }
      result += ch;
    } else {
      result += ch;
    }
  }
  return result;
}

export function parseJsonc(text, source = "<string>") {
  const cleaned = stripJsonc(text);
  if (!cleaned.trim()) {
    throw new Error(`${source}: Empty JSON content`);
  }
  try {
    return JSON.parse(cleaned);
  } catch (err) {
    throw new Error(`${source}: JSON parse error - ${err.message}`);
  }
}
