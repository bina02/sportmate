import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { errorMessage } from "../../api/errors";
import { replaceMySports } from "../../api/users";
import { ME_KEY } from "../../auth/AuthProvider";
import { useAuth } from "../../hooks/useAuth";
import { isProfileSport, useReferenceData } from "../../hooks/useReferenceData";
import { sportCover } from "../../sportCover";
import type { MyProfile } from "../../types/api";
import { StepsBar, useScrollTop } from "./StepsBar";

export function WelcomeSportsPage() {
  const { user } = useAuth();
  // RequireAuth renders this page only once the user is loaded.
  return user ? <SportsForm user={user} /> : null;
}

/** First step after signing up: the sports the player is interested in, as photo cards. */
function SportsForm({ user }: { user: MyProfile }) {
  const { sports } = useReferenceData();
  const navigate = useNavigate();
  useScrollTop();
  const queryClient = useQueryClient();
  const [picked, setPicked] = useState(() => new Set(user.sports.map((s) => s.sport)));
  const playable = sports.filter((s) => isProfileSport(s.code));

  const save = useMutation({
    // Keep the level of a sport already on the profile; a new one starts as 初心者.
    mutationFn: () => {
      const levels = new Map(user.sports.map((s) => [s.sport, s.skill_level]));
      return replaceMySports([...picked].map((sport) => ({ sport, skill_level: levels.get(sport) ?? "BEGINNER" })));
    },
    onSuccess: (me) => {
      queryClient.setQueryData(ME_KEY, me);
      navigate("/welcome/profile");
    },
  });

  const toggle = (code: string) =>
    setPicked((now) => {
      const next = new Set(now);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });

  return (
    <div className="screen welcome">
      <StepsBar step={1} />
      <div className="body welcome-body">
        <h1 className="welcome-title">
          興味のあるスポーツを
          <br />
          選んでください
        </h1>
        <p className="muted small">選んだスポーツの試合をホームでおすすめします。あとから変更できます。</p>
        <div className="sport-cards">
          {playable.map((s) => {
            const cover = sportCover(s.code, s.name);
            const on = picked.has(s.code);
            return (
              <button
                key={s.code}
                type="button"
                className={on ? "sport-card on" : "sport-card"}
                aria-pressed={on}
                onClick={() => toggle(s.code)}
                style={cover.photo ? undefined : { background: cover.gradient }}
              >
                {cover.photo ? (
                  <img src={cover.photo} alt="" loading="lazy" decoding="async" />
                ) : (
                  <span className="sport-card-emoji" aria-hidden="true">
                    {cover.emoji}
                  </span>
                )}
                <span className="sport-card-name">{s.name}</span>
                <span className="sport-card-check" aria-hidden="true" />
              </button>
            );
          })}
        </div>
      </div>
      <div className="footer">
        {save.isError && (
          <p className="alert error" role="alert">
            {errorMessage(save.error)}
          </p>
        )}
        <button className="btn" disabled={picked.size === 0 || save.isPending} onClick={() => save.mutate()}>
          {picked.size === 0 ? "1つ以上選んでください" : save.isPending ? "保存中…" : `次へ(${picked.size}つ選択中)`}
        </button>
        <button type="button" className="text-btn muted center-self" onClick={() => navigate("/welcome/profile")}>
          あとで選ぶ
        </button>
      </div>
    </div>
  );
}
