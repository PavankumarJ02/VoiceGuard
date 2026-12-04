import { NextResponse } from "next/server";

import { getServerSession } from "@/lib/server-bff";

export async function GET() {
  return NextResponse.json(getServerSession());
}
