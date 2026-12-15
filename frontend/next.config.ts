import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // We don't use next/image. This also turns off the public /_next/image endpoint.
  images: { unoptimized: true },
};

export default nextConfig;
