export type NavLink = {
  label: string;
  href: string;
};

export const SIGNED_NAV_LINKS: readonly NavLink[] = [
  { label: "For You", href: "/home" },
  { label: "Discover", href: "/premium/discover" },
  { label: "Library", href: "/library" },
  { label: "Favorites", href: "/favorites" },
  { label: "Write", href: "/write" },
  { label: "Publish", href: "/publish" },
  { label: "Catalog", href: "/books" },
  { label: "Popular", href: "/popular" },
  { label: "Top Rated", href: "/top-rated" },
  { label: "Friends", href: "/friends" },
];

export const GUEST_NAV_LINKS: readonly NavLink[] = [
  { label: "Catalog", href: "/books" },
  { label: "Popular", href: "/popular" },
  { label: "Top Rated", href: "/top-rated" },
];
