const path = require("path");

const root = __dirname;
const backend = path.join(root, "backend-nexuscore");
const frontend = path.join(root, "frontend-nexuscore");
const nodeBin = process.env.NODE_BIN || "/home/ham/.nvm/versions/node/v20.19.4/bin/node";

module.exports = {
  apps: [
    {
      name: "nexuscore-api",
      cwd: backend,
      script: path.join(root, "scripts/pm2-nexuscore-api.sh"),
      args: "",
      interpreter: "none",
      autorestart: true,
      max_restarts: 20,
      min_uptime: "5s",
      kill_timeout: 8000,
      env: {
        PYTHONUNBUFFERED: "1",
      },
    },
    {
      name: "nexuscore-ui",
      cwd: frontend,
      script: nodeBin,
      args: "./node_modules/vite/bin/vite.js --host 0.0.0.0 --port 5173",
      interpreter: "none",
      autorestart: true,
      max_restarts: 20,
      min_uptime: "5s",
      kill_timeout: 5000,
    },
  ],
};
