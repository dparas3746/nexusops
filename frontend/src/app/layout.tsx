import type { Metadata } from "next";
import "./globals.css";
import { AppProvider } from "@/store/AppContext";

export const metadata: Metadata = {
  title: "NexusOps | Enterprise Business Intelligence & Predictive Decision Platform",
  description: "Intelligence Behind Every Business Decision",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#060B18] font-sans text-slate-100 antialiased">
        <AppProvider>{children}</AppProvider>
      </body>
    </html>
  );
}
