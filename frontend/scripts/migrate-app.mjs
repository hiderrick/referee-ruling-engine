import { readdir, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import pg from "pg";

const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) {
  throw new Error("DATABASE_URL is required for application migrations.");
}

const sqlDirectory = fileURLToPath(new URL("../sql/", import.meta.url));
const pool = new pg.Pool({
  connectionString: databaseUrl,
  ssl:
    process.env.PGSSLMODE === "require"
      ? { rejectUnauthorized: false }
      : undefined,
});

try {
  const migrations = (await readdir(sqlDirectory))
    .filter((filename) => filename.endsWith(".sql"))
    .sort();
  for (const migration of migrations) {
    const sql = await readFile(`${sqlDirectory}/${migration}`, "utf8");
    await pool.query(sql);
  }
  process.stdout.write("Application schema is up to date.\n");
} finally {
  await pool.end();
}
