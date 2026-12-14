export const V = "div",
  B = "button";
export function Field({ long = false, change, ...p }: any) {
  const Tag = long ? "textarea" : "input";
  return <Tag {...p} onChange={(e: any) => change(e.target.value)} />;
}
export function Link({ url, children }: any) {
  return (
    <a href={url} target="_blank" rel="noreferrer">
      {children} ↗
    </a>
  );
}
export const read = () => JSON.parse(localStorage.getItem("guide") || "null");
export const save = (x: any) =>
  x
    ? localStorage.setItem("guide", JSON.stringify(x))
    : localStorage.removeItem("guide");
export async function request(x: any, path = "guide") {
  const r = await fetch("/" + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(x),
  });
  if (!r.ok) throw Error();
  return r.json();
}
export const copyText = (text: string) => navigator.clipboard.writeText(text);

export const platform = "web";
