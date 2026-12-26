import type { Metadata } from "next"
import { Geist, Geist_Mono, Newsreader } from "next/font/google"

import { Providers } from "@/app/providers"
import { SiteHeader } from "@/components/layout/site-header"

import "./globals.css"

// next/font downloads the fonts while building and serves them from our own site,
// so a visitor's browser never contacts Google.
const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] })
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] })
const newsreader = Newsreader({ variable: "--font-newsreader", subsets: ["latin"] })

export const metadata: Metadata = {
  title: { default: "CV Builder: every line proven", template: "%s · CV Builder" },
  description: "Build or tailor a CV for one job, without a single invented fact.",
}

/** The frame around every page: fonts, theme, header. */
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // next-themes sets the class before React starts, so the two may differ here.
    <html
      lang="en"
      suppressHydrationWarning
      className={`${geistSans.variable} ${geistMono.variable} ${newsreader.variable} antialiased`}
    >
      <body className="flex min-h-dvh flex-col">
        <Providers>
          <SiteHeader />
          <main className="flex flex-1 flex-col">{children}</main>
        </Providers>
      </body>
    </html>
  )
}
