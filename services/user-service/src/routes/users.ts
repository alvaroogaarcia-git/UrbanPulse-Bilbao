import { Router } from 'express';
import { asyncHandler, parse, requireUser, userIdOf } from '../middleware/http.js';
import {
  IdParam,
  Pagination,
  RenameBody,
  SavedRouteCreateBody,
  StatsQuery,
  TripCreateBody,
  TripsQuery,
  UserUpdateBody,
} from '../schemas/index.js';
import * as routes from '../services/routeService.js';
import * as trips from '../services/tripService.js';
import * as users from '../services/userService.js';
import { signInMethods } from '../oauth/oauthService.js';
import { toSavedRoute } from '../mappers.js';

/** Everything under /users/me — identity comes from X-User-Id (set by the gateway). */
export const usersRouter = Router();
usersRouter.use(requireUser);

// ---------- profile ----------
usersRouter.get('/me', asyncHandler(async (req, res) => {
  res.json(await users.getUser(userIdOf(req)));
}));

usersRouter.patch('/me', asyncHandler(async (req, res) => {
  res.json(await users.updateUser(userIdOf(req), parse(UserUpdateBody, req.body)));
}));

usersRouter.delete('/me', asyncHandler(async (req, res) => {
  await users.deleteUser(userIdOf(req));
  res.status(204).end();
}));

usersRouter.get('/me/sign-in-methods', asyncHandler(async (req, res) => {
  res.json(await signInMethods(userIdOf(req)));
}));

usersRouter.get('/me/export', asyncHandler(async (req, res) => {
  res.setHeader('Content-Disposition', 'attachment; filename="urbanpulse-export.json"');
  res.json(await users.exportUser(userIdOf(req)));
}));

// ---------- saved routes ----------
usersRouter.get('/me/routes', asyncHandler(async (req, res) => {
  const { limit, offset } = parse(Pagination, req.query);
  res.json(await routes.listSavedRoutes(userIdOf(req), limit, offset));
}));

usersRouter.post('/me/routes', asyncHandler(async (req, res) => {
  const body = parse(SavedRouteCreateBody, req.body);
  const created = await routes.createSavedRoute(userIdOf(req), body, req.header('x-request-id'));
  res.status(201).location(`/users/me/routes/${created.id}`).json(created);
}));

usersRouter.get('/me/routes/:routeId', asyncHandler(async (req, res) => {
  const { routeId } = parse(IdParam, req.params);
  res.json(toSavedRoute(await routes.getSavedRouteRow(userIdOf(req), routeId)));
}));

usersRouter.patch('/me/routes/:routeId', asyncHandler(async (req, res) => {
  const { routeId } = parse(IdParam, req.params);
  const { name } = parse(RenameBody, req.body);
  res.json(await routes.renameSavedRoute(userIdOf(req), routeId, name));
}));

usersRouter.delete('/me/routes/:routeId', asyncHandler(async (req, res) => {
  const { routeId } = parse(IdParam, req.params);
  await routes.deleteSavedRoute(userIdOf(req), routeId);
  res.status(204).end();
}));

// ---------- trips ----------
usersRouter.get('/me/trips', asyncHandler(async (req, res) => {
  res.json(await trips.listTrips(userIdOf(req), parse(TripsQuery, req.query)));
}));

usersRouter.post('/me/trips', asyncHandler(async (req, res) => {
  const body = parse(TripCreateBody, req.body);
  res.status(201).json(await trips.createTrip(userIdOf(req), body, req.header('x-request-id')));
}));

// ---------- stats ----------
usersRouter.get('/me/stats', asyncHandler(async (req, res) => {
  const { period } = parse(StatsQuery, req.query);
  res.json(await users.getStats(userIdOf(req), period));
}));
