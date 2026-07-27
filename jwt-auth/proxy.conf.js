module.exports = {
  "/auth": {
    target: "http://localhost:8000",
    secure: false,
    changeOrigin: true,
    logLevel: "debug"
  },
  "/users": {
    target: "http://localhost:8000",
    secure: false,
    changeOrigin: true,
    logLevel: "debug"
  }
};