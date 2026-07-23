import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Bell } from "lucide-react";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-background p-6 text-center">
      <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary text-primary-foreground">
        <Bell className="h-7 w-7" />
      </div>
      <h1 className="text-3xl font-bold">404</h1>
      <p className="max-w-sm text-muted-foreground">
        This page doesn’t exist. It may have been moved, or the link is incorrect.
      </p>
      <Button asChild>
        <Link to="/">Back to SmartBell</Link>
      </Button>
    </div>
  );
}
