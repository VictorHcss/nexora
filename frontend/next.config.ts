import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async headers() {
    return [
      {
        // Clickjacking protection for everything except the embeddable chat iframe,
        // whose frame-ancestors policy is set per widget in middleware.ts.
        source: "/((?!widget/).*)",
        headers: [{ key: "Content-Security-Policy", value: "frame-ancestors 'self'" }],
      },
    ];
  },
};

export default nextConfig;
