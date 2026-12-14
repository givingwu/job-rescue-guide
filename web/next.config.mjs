export default {
  devIndicators: false,
  async rewrites() {
    return ["guide", "reports", "events"].map((path) => ({
      source: "/" + path,
      destination:
        (process.env.DEMO === "1"
          ? "http://127.0.0.1:8170/"
          : "http://127.0.0.1:8168/") + path,
    }));
  },
};
