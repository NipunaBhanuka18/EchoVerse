import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Lint runs in CI separately; the production build only type-checks.
  eslint: { ignoreDuringBuilds: true },
};

export default nextConfig;
