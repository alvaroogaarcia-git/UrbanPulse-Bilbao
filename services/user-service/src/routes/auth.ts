import { Router } from 'express';
import { asyncHandler, parse } from '../middleware/http.js';
import { LoginBody, RegisterBody } from '../schemas/index.js';
import * as auth from '../services/authService.js';

export const authRouter = Router();

authRouter.post(
  '/register',
  asyncHandler(async (req, res) => {
    const body = parse(RegisterBody, req.body);
    res.status(201).json(await auth.register(body));
  }),
);

authRouter.post(
  '/login',
  asyncHandler(async (req, res) => {
    const body = parse(LoginBody, req.body);
    res.json(await auth.login(body.email, body.password));
  }),
);
