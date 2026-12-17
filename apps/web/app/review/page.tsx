import type { Metadata } from "next";
import { ReviewHome } from "./ReviewHome";

export const metadata: Metadata = { title: "Review queue" };

export default function ReviewPage() {
  return <ReviewHome />;
}
