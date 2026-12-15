import type { ReactNode } from "react";

export function WorkspaceHeading({ title, children }: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="workspace-heading">
      <h1>{title}</h1>
      {children}
    </div>
  );
}
