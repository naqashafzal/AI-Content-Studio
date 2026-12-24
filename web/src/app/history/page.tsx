import { redirect } from "next/navigation";

// Project History became "All Videos": one list for every tool. Old links and bookmarks still work.
export default function HistoryPage() {
  redirect("/videos");
}
