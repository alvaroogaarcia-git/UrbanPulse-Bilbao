import { z } from 'zod';

const EnvSchema = z.object({
  PORT: z.coerce.number().int().positive().default(3001),
  DATABASE_URL: z.string().min(1),
  JWT_SECRET: z.string().min(32, 'JWT_SECRET must be at least 32 characters'),
  JWT_EXPIRES_IN_S: z.coerce.number().int().positive().default(3600),
  JWT_ISSUER: z.string().default('urbanpulse-user-service'),
  JWT_AUDIENCE: z.string().default('urbanpulse'),
  BCRYPT_ROUNDS: z.coerce.number().int().min(8).max(15).default(12),
  MOBILITY_URL: z.string().url(),
  INTERNAL_API_KEY: z.string().min(8),
  OPENAPI_PATH: z.string().optional(),
  // Social sign-in (OAuth 2.0 / OpenID Connect). A provider is enabled when both values are set.
  PUBLIC_BASE_URL: z.string().url().default('http://localhost:5173'),
  GOOGLE_CLIENT_ID: z.string().default(''),
  GOOGLE_CLIENT_SECRET: z.string().default(''),
  GITHUB_CLIENT_ID: z.string().default(''),
  GITHUB_CLIENT_SECRET: z.string().default(''),
  CLAUDE_CLIENT_ID: z.string().default(''),
  CLAUDE_CLIENT_SECRET: z.string().default(''),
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
