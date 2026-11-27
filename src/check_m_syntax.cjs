const fs = require("node:fs");
const path = require("node:path");
const parser = require("@microsoft/powerquery-parser");

async function main() {
  const root = path.resolve(__dirname, "..");
  const directory = path.join(root, "power_query");
  const files = fs.readdirSync(directory).filter((file) => file.endsWith(".pq")).sort();
  if (files.length !== 6) throw new Error(`Expected six query scripts; found ${files.length}.`);
  let failures = 0;
  for (const file of files) {
    const source = fs.readFileSync(path.join(directory, file), "utf8");
    const task = await parser.TaskUtils.tryLexParse(parser.DefaultSettings, source);
    if (parser.TaskUtils.isOk(task)) {
      console.log(`PASS ${file}`);
    } else {
      failures += 1;
      console.error(`FAIL ${file}`, task.error || task);
    }
  }
  if (failures) process.exitCode = 1;
  else console.log("Static syntax only: M/Excel execution and data parity remain unverified.");
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
