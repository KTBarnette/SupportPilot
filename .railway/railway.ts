import { defineRailway, project, service, volume } from "railway/iac";

export default defineRailway((ctx) => {
  const data = volume("postgres-data", { region: "us-west2", sizeMB: 512 });
  const db = service("postgres", {
    replicas: 1,
    env: {
      RAILWAY_DOCKERFILE_PATH: "Dockerfile.postgres",
      POSTGRES_DB: "supportpilot",
      POSTGRES_USER: "supportpilot",
      POSTGRES_PASSWORD: ctx.shared.POSTGRES_PASSWORD,
    },
    volumeMounts: { "/var/lib/postgresql/data": data },
  });
  const app = service("app", {
    // The operator uploads an exact reviewed revision after approval.
    replicas: 1,
    healthcheck: "/api/ready",
    healthcheckTimeout: 90,
    env: {
      SUPPORTPILOT_ENV: "production",
      SUPPORTPILOT_ORIGIN: ctx.shared.SUPPORTPILOT_ORIGIN,
      SUPPORTPILOT_REVIEWER_CODE: ctx.shared.SUPPORTPILOT_REVIEWER_CODE,
      DATABASE_URL: ctx.shared.SUPPORTPILOT_DATABASE_URL,
      SUPPORTPILOT_RAG_MODE: "offline",
      SUPPORTPILOT_TOOLS: "offline",
      SUPPORTPILOT_ALLOW_PAID: "0",
      SUPPORTPILOT_RESERVATION_LIMIT_MILLS: "0",
    },
  });

  return project("SupportPilot", { resources: [db, data, app] });
});
