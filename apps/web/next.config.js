/** @type {import('next').NextConfig} */
const isDockerBuild = process.env.DOCKER_BUILD === "true";

const nextConfig = {
  reactStrictMode: true,
  ...(isDockerBuild ? { output: "standalone" } : {}),
  poweredByHeader: false,
  async rewrites() {
    const backendUrl = (
      process.env.INTERNAL_API_URL ||
      process.env.NEXT_PUBLIC_API_URL ||
      "http://localhost:8000"
    ).replace(/\/+$/, "");

    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
