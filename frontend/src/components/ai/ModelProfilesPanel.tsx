import { useState } from "react";
import { Activity, Database, Pencil, Plus } from "lucide-react";

import { testAdminModelProfile } from "../../api/client";
import type { ModelRegistryState } from "../../types";
import {
  STATUS_TEXT,
  describeProfile,
  emptyForm,
  formFromProfile,
  profileStatus,
  usedBy,
  type ModelCheckResult,
  type ProfileForm,
  type RegistryProfile,
} from "./aiConfig";
import { CheckResult } from "./CheckResult";
import { ProfileEditor } from "./ProfileEditor";

interface ModelProfilesPanelProps {
  accessToken: string;
  registry: ModelRegistryState;
  onChanged: () => Promise<void>;
  onOpenEmbedding: () => void;
}

const STATUS_CLASS = {
  ready: "status-success", unchecked: "status-warning", error: "status-danger",
  unapproved: "status-warning",
} as const;

function ProfileCard({ profile, registry, checking, check, onCheck, onEdit, onOpenEmbedding }: {
  profile: RegistryProfile;
  registry: ModelRegistryState;
  checking: boolean;
  check?: ModelCheckResult;
  onCheck: () => void;
  onEdit: () => void;
  onOpenEmbedding: () => void;
}) {
  const status = profileStatus(profile);
  const uses = usedBy(registry, profile.profile_id);
  const embedding = profile.capabilities.includes("embedding");
  return (
    <article className="ai-profile">
      <div className="ai-profile-head">
        <div>
          <strong>{profile.profile_id}</strong>
          <span className="evidence-meta"> · {describeProfile(profile)}</span>
        </div>
        <span className={`status-pill ${STATUS_CLASS[status]}`}>{STATUS_TEXT[status]}</span>
      </div>
      <p className="evidence-meta">
        Model <code>{profile.model_id}</code>
        {embedding ? " · tạo vector (embedding)" : ` · ${profile.capabilities.length} chức năng`}
        {uses.length > 0 ? ` · đang dùng cho: ${uses.join("; ")}` : " · chưa được phân công"}
      </p>
      <div className="form-actions">
        <button className="secondary-button" disabled={checking} onClick={onCheck} type="button">
          <Activity aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
          {checking ? "Đang kiểm tra…" : "Kiểm tra kết nối"}
        </button>
        <button className="secondary-button" onClick={onEdit} type="button">
          <Pencil aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
          Sửa
        </button>
        {embedding && (
          <button className="secondary-button" onClick={onOpenEmbedding} type="button">
            <Database aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
            Quản lý embedding
          </button>
        )}
      </div>
      {check && <CheckResult result={check} title={`Kết quả kiểm tra ${profile.profile_id}`} />}
    </article>
  );
}

/**
 * "Mô hình AI": saved local AI profiles with their status, and the form to add or edit one.
 */
export function ModelProfilesPanel({
  accessToken, registry, onChanged, onOpenEmbedding,
}: ModelProfilesPanelProps) {
  const [editor, setEditor] = useState<{ form: ProfileForm; key: string } | undefined>();
  const [checks, setChecks] = useState<Record<string, ModelCheckResult>>({});
  const [checking, setChecking] = useState<string>();
  const [notice, setNotice] = useState<string>();
  const [error, setError] = useState<string>();
  const localProfiles = registry.profiles.filter((item) => item.privacy_zone !== "public");

  function openNew() {
    setNotice(undefined);
    setEditor({ form: emptyForm(), key: `new-local-${Date.now()}` });
  }

  async function check(profile: RegistryProfile) {
    setChecking(profile.profile_id);
    setError(undefined);
    try {
      const result = await testAdminModelProfile(accessToken, profile.profile_id);
      setChecks((current) => ({ ...current, [profile.profile_id]: result }));
      await onChanged();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Không kiểm tra được hồ sơ.");
    } finally {
      setChecking(undefined);
    }
  }

  return (
    <div className="admin-grid ai-grid" aria-label="Mô hình AI">
      <section className="admin-card">
        <div className="admin-card-title-row">
          <h2>Mô hình AI ({localProfiles.length})</h2>
          <div className="form-actions">
            <button className="primary-button" onClick={openNew} type="button">
              <Plus aria-hidden="true" className="ui-icon" size={15} strokeWidth={1.75} />
              Thêm mô hình AI
            </button>
          </div>
        </div>
        {notice && <p className="status-pill status-success" role="status">{notice}</p>}
        {error && <p className="status-pill status-danger" role="alert">{error}</p>}
        {localProfiles.length === 0 && (
          <p className="evidence-meta">
            Chưa có mô hình AI nội bộ nào. Thêm hồ sơ Ollama, vLLM hoặc llama.cpp chạy trên máy này
            hoặc máy chủ trong LAN.
          </p>
        )}
        <div className="ai-profile-group">
          {localProfiles.map((profile) => (
            <ProfileCard
              check={checks[profile.profile_id]}
              checking={checking === profile.profile_id}
              key={profile.profile_id}
              onCheck={() => void check(profile)}
              onEdit={() => {
                setNotice(undefined);
                setEditor({ form: formFromProfile(profile), key: `edit-${profile.profile_id}` });
              }}
              onOpenEmbedding={onOpenEmbedding}
              profile={profile}
              registry={registry}
            />
          ))}
        </div>
      </section>

      {editor && (
        <section className="admin-card">
          <h2>{editor.form.editing ? `Sửa ${editor.form.name}` : "Thêm mô hình AI"}</h2>
          <ProfileEditor
            accessToken={accessToken}
            initial={editor.form}
            key={editor.key}
            onCancel={() => setEditor(undefined)}
            onSaved={async (message) => {
              setEditor(undefined);
              setNotice(message);
              await onChanged();
            }}
          />
        </section>
      )}
    </div>
  );
}
