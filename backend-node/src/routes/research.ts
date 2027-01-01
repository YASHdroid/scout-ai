
import { Router, Response } from "express";
import axios from "axios";
import multer from "multer";
import FormData from "form-data";

import {
  authenticate,
  AuthRequest,
} from "../middleware/authMiddleware";

import {
  standardResearchLimiter,
  deepResearchLimiter,
  pdfUploadLimiter,
  pdfChatLimiter,
  conversationLimiter,
} from "../middleware/rateLimiters";

const router = Router();

// Axios errors carry request headers, including the internal secret.
function logError(label: string, error: unknown) {
  if (axios.isAxiosError(error)) {
    console.error(
      label,
      error.code,
      error.response?.status,
      error.response?.data
    );
  } else {
    console.error(
      label,
      error instanceof Error ? error.message : "unknown error"
    );
  }
}

const PYTHON_URL =
  process.env.PYTHON_URL || "http://127.0.0.1:8000";

const INTERNAL_API_SECRET = process.env.INTERNAL_API_SECRET;

function internalHeaders() {
  if (!INTERNAL_API_SECRET) {
    throw new Error("INTERNAL_API_SECRET is not configured.");
  }

  return {
    "X-Internal-Secret": INTERNAL_API_SECRET,
  };
}

const pdfUpload = multer({
  storage: multer.memoryStorage(),
  limits: {
    fileSize: 25 * 1024 * 1024,
  },
  fileFilter: (_req, file, callback) => {
    const isPdf =
      file.mimetype === "application/pdf" ||
      file.originalname.toLowerCase().endsWith(".pdf");

    callback(null, isPdf);
  },
});

// Standard Research
router.post(
  "/",
  authenticate,
  standardResearchLimiter,
  async (req: AuthRequest, res: Response) => {
    const query =
      typeof req.body?.query === "string"
        ? req.body.query.trim()
        : "";

    if (query.length < 5 || query.length > 2000) {
      return res.status(400).json({
        success: false,
        error: "Query must contain 5 to 2000 characters.",
      });
    }

    try {
      const response = await axios.post(
        `${PYTHON_URL}/research`,
        { query },
        {
          timeout: 180000,
          headers: internalHeaders(),
        }
      );

      return res.status(200).json(response.data);
    } catch (error: unknown) {
      logError("Standard Research error", error);

      return res.status(502).json({
        success: false,
        error: "Standard Research service failed.",
      });
    }
  }
);

// Upload and index a PDF
router.post(
  "/documents",
  authenticate,
  pdfUploadLimiter,
  pdfUpload.single("file"),
  async (req: AuthRequest, res: Response) => {
    if (!req.user) {
      return res.status(401).json({
        success: false,
        error: "Authentication required.",
      });
    }

    if (!req.file) {
      return res.status(400).json({
        success: false,
        error: "Please select a valid PDF file.",
      });
    }

    try {
      const form = new FormData();

      form.append("user_id", String(req.user.id));

      form.append("file", req.file.buffer, {
        filename: req.file.originalname,
        contentType: "application/pdf",
      });

      const response = await axios.post(
        `${PYTHON_URL}/documents`,
        form,
        {
          headers: {
            ...form.getHeaders(),
            ...internalHeaders(),
          },
          timeout: 300000,
          maxBodyLength: Infinity,
          maxContentLength: Infinity,
        }
      );

      return res.status(201).json({
        success: true,
        ...response.data,
      });
    } catch (error: unknown) {
      logError("PDF upload error", error);

      if (axios.isAxiosError(error)) {
        const detail = error.response?.data?.detail;
        const status = error.response?.status;

        if (typeof detail === "string" && status && status !== 403) {
          return res.status(status).json({
            success: false,
            error: detail,
          });
        }
      }

      return res.status(502).json({
        success: false,
        error:
          "PDF upload or indexing failed. Check the Python service logs.",
      });
    }
  }
);

// Create a conversation linked to the uploaded document
router.post(
  "/conversations",
  authenticate,
  conversationLimiter,
  async (req: AuthRequest, res: Response) => {
    if (!req.user) {
      return res.status(401).json({
        success: false,
        error: "Authentication required.",
      });
    }

    const documentId = Number(req.body?.document_id);

    if (!Number.isInteger(documentId) || documentId <= 0) {
      return res.status(400).json({
        success: false,
        error: "A valid document_id is required.",
      });
    }

    try {
      const response = await axios.post(
        `${PYTHON_URL}/conversations`,
        {
          document_id: documentId,
          user_id: req.user.id,
        },
        {
          timeout: 15000,
          headers: internalHeaders(),
        }
      );

      return res.status(201).json({
        success: true,
        ...response.data,
      });
    } catch (error: unknown) {
      logError("Conversation creation error", error);

      return res.status(502).json({
        success: false,
        error: "Could not create the document conversation.",
      });
    }
  }
);

// Chat with the uploaded PDF
router.post(
  "/chat",
  authenticate,
  pdfChatLimiter,
  async (req: AuthRequest, res: Response) => {
    if (!req.user) {
      return res.status(401).json({
        success: false,
        error: "Authentication required.",
      });
    }

    const conversationId = Number(req.body?.conversation_id);

    const query =
      typeof req.body?.query === "string"
        ? req.body.query.trim()
        : "";

    if (!Number.isInteger(conversationId) || conversationId <= 0) {
      return res.status(400).json({
        success: false,
        error: "A valid conversation_id is required.",
      });
    }

    if (query.length < 1 || query.length > 2000) {
      return res.status(400).json({
        success: false,
        error: "Query must contain 1 to 2000 characters.",
      });
    }

    try {
      const response = await axios.post(
        `${PYTHON_URL}/chat`,
        {
          conversation_id: conversationId,
          query,
          user_id: req.user.id,
        },
        {
          timeout: 180000,
          headers: internalHeaders(),
        }
      );

      if (response.data?.error) {
        return res.status(404).json({
          success: false,
          error: response.data.error,
        });
      }

      return res.status(200).json(response.data);
    } catch (error: unknown) {
      logError("Document chat error", error);

      return res.status(502).json({
        success: false,
        error: "Could not answer the question about this PDF.",
      });
    }
  }
);

// Research service health check
router.get(
  "/health",
  authenticate,
  async (_req: AuthRequest, res: Response) => {
    try {
      const response = await axios.get(
        `${PYTHON_URL}/health`,
        {
          timeout: 5000,
          headers: internalHeaders(),
        }
      );

      return res.json({
        success: true,
        node: "running",
        python: response.data,
      });
    } catch (error: unknown) {
      logError("Research health check failed", error);

      return res.status(502).json({
        success: false,
        error: "Python AI service is unavailable.",
      });
    }
  }
);

// Deep Research
router.post(
  "/advanced",
  authenticate,
  deepResearchLimiter,
  async (req: AuthRequest, res: Response) => {
    if (!req.user) {
      return res.status(401).json({
        success: false,
        error: "Authentication required.",
      });
    }

    const query =
      typeof req.body?.query === "string"
        ? req.body.query.trim()
        : "";

    const rawDocumentId = req.body?.document_id;

    const documentId =
      rawDocumentId === undefined || rawDocumentId === null
        ? undefined
        : Number(rawDocumentId);

    if (query.length < 5 || query.length > 2000) {
      return res.status(400).json({
        success: false,
        error: "Query must contain 5 to 2000 characters.",
      });
    }

    if (
      documentId !== undefined &&
      (!Number.isInteger(documentId) || documentId <= 0)
    ) {
      return res.status(400).json({
        success: false,
        error: "document_id must be a positive integer.",
      });
    }

    try {
      const response = await axios.post(
        `${PYTHON_URL}/research/advanced`,
        {
          query,
          user_id: req.user.id,
          ...(documentId !== undefined
            ? { document_id: documentId }
            : {}),
        },
        {
          timeout: 0,
          headers: {
            "Content-Type": "application/json",
            ...internalHeaders(),
          },
        }
      );

      return res.status(200).json(response.data);
    } catch (error: unknown) {
      logError("Deep Research error", error);

      return res.status(502).json({
        success: false,
        error: "Advanced Research service failed.",
      });
    }
  }
);

export default router;
