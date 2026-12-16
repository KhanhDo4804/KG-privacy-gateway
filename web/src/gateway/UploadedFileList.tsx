import { useState } from "react";
import { Eye, FileText, ListTree, Network, type LucideIcon } from "lucide-react";
import { FILE_FIELDS, type FileField, type UploadedFiles } from "./api";
import { num } from "./adminFormat";
import FileViewer, { type ViewedFile } from "./FileViewer";

export const FILE_GUIDE: Record<FileField, { label: string; hint: string; icon: LucideIcon }> = {
  ban_nhap: {
    label: "File cần kiểm định",
    icon: FileText,
    hint: "Chọn bản dữ liệu mà quy trình che xuất ra, đúng loại đã chọn ở trên. Mỗi dòng gồm 3 cột, lần lượt là nút đầu, quan hệ và nút cuối.",
  },
  anh_xa: {
    label: "Bảng ánh xạ",
    icon: ListTree,
    hint: "Chọn bảng ánh xạ đi kèm file cần kiểm định. Mỗi dòng gồm 2 cột, lần lượt là mã ANO_ và khóa tên như trong Knowledge Graph gốc.",
  },
  kg_goc: {
    label: "Knowledge Graph gốc",
    icon: Network,
    hint: "Chọn đồ thị nguồn trước khi che, cùng bộ dữ liệu với file cần kiểm định. Mỗi dòng gồm 3 cột, lần lượt là nút đầu, quan hệ và nút cuối.",
  },
};

/** Các file của một lần kiểm định. Bấm vào file thì tải và hiện nội dung cùng thống kê; mỗi lần mở máy chủ ghi một dòng nhật ký. */
export default function UploadedFileList({ files, load, note }: {
  files: UploadedFiles; load: (field: FileField) => Promise<string>; note?: string;
}) {
  const [viewed, setViewed] = useState<ViewedFile | null>(null);
  if (!Object.keys(files).length) return null;
  return (
    <section className="gw-card" aria-labelledby="gw-uploaded-files-title">
      <h2 id="gw-uploaded-files-title" className="gw-h2">File đã tải lên</h2>
      {note && <p className="gw-small">{note}</p>}
      <div className="gw-grid gw-grid-3">
        {FILE_FIELDS.map(({ field }) => {
          const file = files[field];
          if (!file) return null;
          const { label, icon: Icon } = FILE_GUIDE[field];
          return (
            <button type="button" className="gw-slot gw-file-preview-button" key={field} aria-haspopup="dialog"
              onClick={() => setViewed({ label, name: file.name, mapping: field === "anh_xa", load: () => load(field) })}>
              <span className="gw-slot-icon"><Icon size={19} aria-hidden="true" /></span>
              <span className="gw-slot-body">
                <span className="gw-slot-label">{label}</span>
                <span className="gw-slot-name" title={file.name}>{file.name}</span>
                <span className="gw-small">{num(file.bytes)} byte</span>
              </span>
              <span className="gw-file-open"><Eye size={16} aria-hidden="true" /> Xem</span>
            </button>
          );
        })}
      </div>
      {viewed && <FileViewer file={viewed} onClose={() => setViewed(null)} />}
    </section>
  );
}
