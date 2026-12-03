/** Request validation — mirrors api/user-service.openapi.yaml */
import { z } from 'zod';

export const TravelMode = z.enum(['walking', 'cycling', 'ebike']);
export type TravelMode = z.infer<typeof TravelMode>;

export const RegisterBody = z.object({
  email: z.string().trim().toLowerCase().email().max(255),
  password: z.string().min(8).max(72),
  displayName: z.string().trim().min(1).max(80),
  acceptPrivacyPolicy: z.literal(true, {
    errorMap: () => ({ message: 'The privacy policy must be accepted' }),
  }),
  consentHistory: z.boolean().default(false),
});

export const LoginBody = z.object({
  email: z.string().trim().toLowerCase().email(),
  password: z.string().min(1),
});

export const UserUpdateBody = z
  .object({
    displayName: z.string().trim().min(1).max(80).optional(),
    defaultMode: TravelMode.optional(),
    consentHistory: z.boolean().optional(),
  })
  .strict()
  .refine((v) => Object.keys(v).length > 0, { message: 'At least one field is required' });

export const Pagination = z.object({
  limit: z.coerce.number().int().min(1).max(100).default(20),
  offset: z.coerce.number().int().min(0).default(0),
});

export const SavedRouteCreateBody = z.object({
  planId: z.string().uuid(),
  altIndex: z.number().int().min(0).max(2),
  name: z.string().trim().min(1).max(100),
});

export const RenameBody = z.object({ name: z.string().trim().min(1).max(100) });

const travelledAt = z
  .string()
  .datetime({ offset: true })
  .refine((v) => new Date(v).getTime() <= Date.now() + 5 * 60_000, 'travelledAt cannot be in the future')
  .optional();

export const TripCreateBody = z.union([
  z.object({ planId: z.string().uuid(), altIndex: z.number().int().min(0).max(2), travelledAt }).strict(),
  z.object({ savedRouteId: z.string().uuid(), travelledAt }).strict(),
]);
export type TripCreateBody = z.infer<typeof TripCreateBody>;

const isoDate = z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Expected YYYY-MM-DD');

export const TripsQuery = Pagination.extend({
  from: isoDate.optional(),
  to: isoDate.optional(),
});

export const StatsQuery = z.object({
  period: z.enum(['week', 'month', 'year', 'all']).default('all'),
});
export type StatsPeriod = z.infer<typeof StatsQuery>['period'];

export const IdParam = z.object({ routeId: z.string().uuid() });
