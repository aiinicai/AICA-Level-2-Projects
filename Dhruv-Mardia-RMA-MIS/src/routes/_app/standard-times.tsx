import { createFileRoute, redirect } from "@tanstack/react-router";

export const Route = createFileRoute("/_app/standard-times")({
  beforeLoad: () => { throw redirect({ to: "/task-master", statusCode: 301 }); },
});
