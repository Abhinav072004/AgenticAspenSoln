import { NextResponse, type NextRequest } from "next/server";

// Fast redirect for signed-out visitors. The backend still authorizes every API call.
export function middleware(req: NextRequest) {
  if (!req.cookies.has("aspen_session")) {
    const url = req.nextUrl.clone();
    url.pathname = "/login";
    url.search = `?next=${encodeURIComponent(req.nextUrl.pathname)}`;
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = { matcher: ["/app/:path*"] };
