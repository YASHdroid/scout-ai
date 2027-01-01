import { rateLimit } from "express-rate-limit";
import { AuthRequest } from "./authMiddleware";

const createIpLimiter = (
  windowMs: number,
  limit: number,
  message: string
) =>
  rateLimit({
    windowMs,
    limit,
    standardHeaders: true,
    legacyHeaders: false,
    message: {
      success: false,
      error: message,
    },
  });

const createUserLimiter = (
  windowMs: number,
  limit: number,
  message: string
) =>
  rateLimit({
    windowMs,
    limit,
    standardHeaders: true,
    legacyHeaders: false,
    keyGenerator: (req) => {
      const authReq = req as AuthRequest;
      return `user:${authReq.user!.id}`;
    },
    message: {
      success: false,
      error: message,
    },
  });

// Authentication limits — currently keyed by IP.
export const signupLimiter = createIpLimiter(
  15 * 60 * 1000,
  5,
  "Too many signup attempts. Please try again later."
);

export const loginLimiter = createIpLimiter(
  15 * 60 * 1000,
  10,
  "Too many login attempts. Please try again later."
);

export const googleLoginLimiter = createIpLimiter(
  15 * 60 * 1000,
  10,
  "Too many Google login attempts. Please try again later."
);

// Research limits — keyed by authenticated user ID.
export const standardResearchLimiter = createUserLimiter(
  15 * 60 * 1000,
  10,
  "Too many research requests. Please try again later."
);

export const deepResearchLimiter = createUserLimiter(
  60 * 60 * 1000,
  3,
  "Deep Research limit reached. Please try again later."
);

export const pdfUploadLimiter = createUserLimiter(
  60 * 60 * 1000,
  5,
  "Too many PDF uploads. Please try again later."
);

export const pdfChatLimiter = createUserLimiter(
  15 * 60 * 1000,
  20,
  "Too many PDF chat requests. Please try again later."
);

export const conversationLimiter = createUserLimiter(
  15 * 60 * 1000,
  10,
  "Too many conversation requests. Please try again later."
);