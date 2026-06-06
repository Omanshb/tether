import { redirect } from "next/navigation";

/** Calls UI lives on the dashboard; keep route for old links. */
export default function CallsPageRedirect() {
  redirect("/");
}
