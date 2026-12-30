import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ShramSetu — बोलकर काम का प्रोफ़ाइल",
  description: "Hindi and Marathi voice profile for daily-wage workers",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#e3eee6" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="hi">
      <body>{children}</body>
    </html>
  );
}
