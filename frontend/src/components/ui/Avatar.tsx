type Person = { nickname: string; avatar_url?: string | null };

/** A round picture, or the first letter of the nickname when there is none. */
export function Avatar({ person, size }: { person: Person; size?: "sm" | "lg" | "xl" }) {
  return (
    <span className={size ? `avatar ${size}` : "avatar"} aria-hidden="true">
      {person.avatar_url ? <img src={person.avatar_url} alt="" /> : person.nickname.slice(0, 1)}
    </span>
  );
}
