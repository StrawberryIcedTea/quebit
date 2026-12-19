import path from "node:path";

import type { NextConfig } from "next";

// The Python server (uv run quebit-web) owns everything under /api. The
// interface calls /api/... on its own address and Next passes it through.
const API = process.env.QUEBIT_API ?? "http://127.0.0.1:8642";

// The documentation is the markdown in the repository's docs/ folder, two
// levels up from here. src/lib/docs.ts reads it from this path.
const DOCS = process.env.QUEBIT_DOCS ?? path.resolve(process.cwd(), "..", "..", "docs");

const nextConfig: NextConfig = {
  env: { QUEBIT_DOCS: DOCS },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API}/api/:path*` }];
  },
  experimental: {
    // Recording a benchmark run can take a couple of minutes.
    proxyTimeout: 600_000,
  },
};

export default nextConfig;
