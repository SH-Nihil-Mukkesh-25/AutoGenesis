import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Keep root deterministic in monorepo-like environments with extra lockfiles.
  turbopack: {
    root: process.cwd(),
  },
};

export default nextConfig;
