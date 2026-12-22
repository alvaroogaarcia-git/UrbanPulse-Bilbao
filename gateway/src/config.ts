import { z } from 'zod';

const EnvSchema = z.object({
  PORT: z.coerce.number().int().positive().default(8080),
  JWT_SECRET: z.string().min(32, 'JWT_SECRET must be at least 32 characters'),
  JWT_ISSUER: z.string().default('urbanpulse-user-service'),
  JWT_AUDIENCE: z.string().default('urbanpulse'),
  USER_SERVICE_URL: z.string().url(),
  MOBILITY_SERVICE_URL: z.string().url(),
  CORS_ORIGINS: z.string().default('http://localhost:5173'),
  API_SPECS_DIR: z.string().optional(),
  DOWNSTREAM_TIMEOUT_MS: z.coerce.number().int().positive().default(3000),
  PROXY_TIMEOUT_MS: z.coerce.number().int().positive().default(15000),
  // The assistant makes several LLM round trips (tool calls): it gets a longer budget.
  ASSISTANT_TIMEOUT_MS: z.coerce.number().int().positive().default(150000),
});

export type Config = z.infer<typeof EnvSchema>;
let cached: Config | undefined;

export function config(): Config {
  if (!cached) {
    const parsed = EnvSchema.safeParse(process.env);
    if (!parsed.success) {
      const issues = parsed.error.issues.map((i) => `${i.path.join('.')}: ${i.message}`).join('; ');
      throw new Error(`Invalid environment: ${issues}`);
    }
    cached = parsed.data;
  }
  return cached;
}
