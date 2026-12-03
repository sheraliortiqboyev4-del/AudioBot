const path = require("path");

module.exports = {
  apps: [
    {
      name: "audio-tools-bot",
      cwd: __dirname,
      script: path.join(__dirname, "run_bot.sh"),
      interpreter: "/bin/bash",
      exec_mode: "fork",
      instances: 1,
      autorestart: true,
      watch: false,
      restart_delay: 5000,
      min_uptime: "10s",
      max_restarts: 10,
      kill_timeout: 30000,
      env: {
        PYTHONUNBUFFERED: "1",
      },
    },
  ],
};
