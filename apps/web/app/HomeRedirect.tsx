"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Spinner } from "@/components/ui";
import { getAuth, homeFor } from "@/lib/auth";

export function HomeRedirect() {
  const router = useRouter();
  useEffect(() => {
    const auth = getAuth();
    router.replace(auth ? homeFor(auth.user.role) : "/login");
  }, [router]);
  return (
    <div className="mx-auto w-full max-w-md px-4">
      <Spinner />
    </div>
  );
}
