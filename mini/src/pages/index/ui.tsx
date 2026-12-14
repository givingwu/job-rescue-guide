import { useState } from "react";
import { View, Button, Input, Textarea } from "@tarojs/components";
import Taro from "@tarojs/taro";
export const V = View,
  B = Button;
export function Field({ long, change, maxLength, ...props }: any) {
  const p = {
    ...props,
    maxlength: maxLength,
    onInput: (e: any) => change(e.detail.value),
  };
  return long ? <Textarea {...p} /> : <Input {...p} />;
}
export function Link({ url, children }: any) {
  const [status, setStatus] = useState("复制网址");
  async function copy() {
    try {
      await Taro.setClipboardData({ data: url });
      setStatus("已复制");
    } catch {
      setStatus("复制失败，点击重试");
    }
    setTimeout(() => setStatus("复制网址"), 2500);
  }
  return (
    <Button className="plain" onClick={copy}>
      {children} · {status}
    </Button>
  );
}
export const read = () => Taro.getStorageSync("guide");
export const save = (x: any) =>
  x ? Taro.setStorageSync("guide", x) : Taro.removeStorageSync("guide");
export async function request(data: any, path = "guide") {
  const r = await Taro.request({
    url: "http://127.0.0.1:8168/" + path,
    method: "POST",
    data,
  });
  if (r.statusCode !== 200) throw Error();
  return r.data;
}
export const copyText = (data: string) => Taro.setClipboardData({ data });

export const platform = "mini";
