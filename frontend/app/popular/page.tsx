import type { Metadata } from "next";

import RankedBooksPage from "@/components/books/ranked-books-page";

export const metadata: Metadata = { title: "Popular books · LivrUSP" };

export default function PopularPage() {
  return <RankedBooksPage ranking="popular" />;
}
