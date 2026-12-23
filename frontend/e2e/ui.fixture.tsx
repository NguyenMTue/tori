import "../src/tokens.css";
import "virtual:theme.css";
import { useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router";

import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger } from "../src/components/ui/alert-dialog";
import { Badge } from "../src/components/ui/badge";
import { Button } from "../src/components/ui/button";
import { Checkbox } from "../src/components/ui/checkbox";
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogTitle, DialogTrigger } from "../src/components/ui/dialog";
import { Input } from "../src/components/ui/input";
import { NativeSelect, NativeSelectOption } from "../src/components/ui/native-select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../src/components/ui/tabs";
import { Textarea } from "../src/components/ui/textarea";
import { ToggleGroup, ToggleGroupItem } from "../src/components/ui/toggle-group";
import { Toaster, toast } from "../src/components/ui/toast";
import { Look } from "../src/look";
import { PhoneMenu } from "../src/shop-menu";

function Page() {
  const [sent, setSent] = useState<string[]>([]);
  const [view, setView] = useState(["front"]);
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSent([...sent, new URLSearchParams(new FormData(event.currentTarget) as never).toString()]);
  };
  return <main>
    <form aria-label="blocked" onSubmit={send}>
      <label>Tên<Input name="name" /></label>
      <Button type="submit" disabled disabledReason="Chưa chọn cửa hàng">Đặt lịch</Button>
      <Button type="submit" loading>Đang gửi</Button>
    </form>
    <form aria-label="open" onSubmit={send}>
      <label>Email<Input name="email" type="email" error="Email chưa đúng" /></label>
      <label>Ghi chú<Textarea name="note" error="Quá dài" /></label>
      <label>Cỡ<NativeSelect name="size" error="Hãy chọn cỡ"><NativeSelectOption value="M">M</NativeSelectOption></NativeSelect></label>
      {["2", "3", "4"].map((day) => <label key={day}><Checkbox name="day" value={day} defaultChecked={day !== "3"} />Thứ {day}</label>)}
      <Button type="submit">Gửi</Button>
    </form>
    <output>{sent.join(" ")}</output>
    <Dialog>
      <DialogTrigger>Xóa ảnh</DialogTrigger>
      <DialogContent><DialogTitle>Xóa ảnh này?</DialogTitle><DialogFooter><DialogClose>Giữ lại</DialogClose></DialogFooter></DialogContent>
    </Dialog>
    <Tabs defaultValue="new">
      <TabsList aria-label="Đơn hàng"><TabsTrigger value="new">Mới</TabsTrigger><TabsTrigger value="done">Xong</TabsTrigger></TabsList>
      <TabsContent value="new">Hai đơn mới</TabsContent>
      <TabsContent value="done">Chưa có đơn xong</TabsContent>
    </Tabs>
    <AlertDialog>
      <AlertDialogTrigger render={<Button variant="outline" />}>Cất bài</AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader><AlertDialogTitle>Cất bài viết?</AlertDialogTitle><AlertDialogDescription>Không thể sửa lại.</AlertDialogDescription></AlertDialogHeader>
        <AlertDialogFooter><AlertDialogCancel>Hủy</AlertDialogCancel><AlertDialogAction>Đồng ý</AlertDialogAction></AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
    <ToggleGroup aria-label="Góc nhìn" value={view} onValueChange={setView}>
      <ToggleGroupItem value="front">Trước</ToggleGroupItem><ToggleGroupItem value="side">Ngang</ToggleGroupItem>
    </ToggleGroup>
    <Button aria-pressed>Đang xem</Button>
    <Badge variant="destructive">Hết hàng</Badge>
    <MemoryRouter><PhoneMenu locale="vi" /></MemoryRouter>
    <Button onClick={() => toast.add({ title: "Đã lưu" })}>Lưu</Button>
  </main>;
}

createRoot(document.getElementById("root")!).render(<Look locale="vi" dark={false}><Toaster><Page /></Toaster></Look>);
