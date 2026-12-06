import { NextResponse } from "next/server";

import { fetchBackendHealth } from "@/lib/backend";

export async function GET(): Promise<NextResponse> {
  try {
    const health = await fetchBackendHealth();
    return NextResponse.json(health, { status: 200 });
  } catch {
    return NextResponse.json(
      {
        status: "unreachable",
        message: "FastAPI backend is not reachable at the configured server URL.",
      },
      { status: 503 },
    );
  }
}
