import type { Metadata } from "next";

import RankedBooksPage from "@/components/books/ranked-books-page";

export const metadata: Metadata = { title: "Top rated books · LivrUSP" };

export default function TopRatedPage() {
  return <RankedBooksPage ranking="top-rated" />;
}
