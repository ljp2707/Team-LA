import { useEffect, useState } from "react";
import { REAUTH_EVENT } from "../api/client";
import { Button } from "./ui/Button";
import { Dialog } from "./ui/Dialog";

/** Where to come back to after signing in again: the page the admin is on now. */
function reauthHref(): string {
  const here = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  return `/auth/reauth?next=${encodeURIComponent(here)}`;
}

/**
 * Sensitive admin actions (changing people and roles, exports) need a recent sign-in
 * (findings F44). When the server asks for one, offer to sign in again with Google and
 * come back to this page. Nothing was changed, so the admin just tries again after.
 */
export function ReauthDialog() {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const show = () => setOpen(true);
    window.addEventListener(REAUTH_EVENT, show);
    return () => window.removeEventListener(REAUTH_EVENT, show);
  }, []);

  return (
    <Dialog
      open={open}
      title="Please sign in again"
      onClose={() => setOpen(false)}
      actions={
        <>
          <Button variant="outline" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button href={reauthHref()} variant="dark">
            Sign in again
          </Button>
        </>
      }
    >
      <p>For your security, please sign in again to do this.</p>
      <p className="muted">Google will ask for your password, then bring you back here. Nothing has been changed yet.</p>
    </Dialog>
  );
}
