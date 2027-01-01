const configured = process.env.NEXT_PUBLIC_API_URL;

if (!configured && process.env.NODE_ENV === "production") {
  console.error("NEXT_PUBLIC_API_URL is not set. API calls will fail.");
}

// The Node backend listens on 3001; 3000 is the Next.js dev server.
export const API_BASE = (configured || "http://localhost:3001/api").replace(/\/+$/, "");