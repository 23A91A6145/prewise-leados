import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse } from "next/server";

export async function GET(): Promise<NextResponse> {
  try {
    const filePath = path.resolve(process.cwd(), "..", "evaluation", "results", "latest.json");
    const raw = await readFile(filePath, "utf-8");
    const parsed: unknown = JSON.parse(raw);
    return NextResponse.json(parsed, { status: 200 });
  } catch {
    return NextResponse.json(
      {
        detail:
          "Evaluation report file (evaluation/results/latest.json) not found. Run `uv run --project backend python -m evaluation.runner` first.",
      },
      { status: 404 },
    );
  }
}
