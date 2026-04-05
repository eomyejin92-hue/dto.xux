import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from yt_dlp import YoutubeDL


class PlaylistVideoApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Playlist to Video MVP")
        self.root.geometry("740x420")

        self.url_var = tk.StringVar()
        self.cover_var = tk.StringVar()
        self.output_var = tk.StringVar(value=str(Path.cwd() / "output.mp4"))
        self.status_var = tk.StringVar(value="대기 중")

        self._build_ui()

    def _build_ui(self):
        frame = tk.Frame(self.root, padx=16, pady=16)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(frame, text="플레이리스트 URL").grid(row=0, column=0, sticky="w")
        tk.Entry(frame, textvariable=self.url_var, width=78).grid(row=1, column=0, columnspan=2, sticky="we", pady=(0, 12))

        tk.Label(frame, text="커버 이미지").grid(row=2, column=0, sticky="w")
        tk.Entry(frame, textvariable=self.cover_var, width=62).grid(row=3, column=0, sticky="we")
        tk.Button(frame, text="찾아보기", command=self.select_cover).grid(row=3, column=1, padx=(8, 0))

        tk.Label(frame, text="출력 파일(.mp4)").grid(row=4, column=0, sticky="w", pady=(12, 0))
        tk.Entry(frame, textvariable=self.output_var, width=62).grid(row=5, column=0, sticky="we")
        tk.Button(frame, text="저장 위치", command=self.select_output).grid(row=5, column=1, padx=(8, 0))

        tk.Button(frame, text="실행", command=self.start_job, height=2).grid(row=6, column=0, columnspan=2, sticky="we", pady=(20, 10))

        tk.Label(frame, text="상태").grid(row=7, column=0, sticky="w")
        tk.Label(frame, textvariable=self.status_var, anchor="w", justify="left", wraplength=680).grid(
            row=8, column=0, columnspan=2, sticky="we"
        )

        frame.grid_columnconfigure(0, weight=1)

    def set_status(self, text: str):
        self.status_var.set(text)
        self.root.update_idletasks()

    def select_cover(self):
        file_path = filedialog.askopenfilename(
            title="커버 이미지 선택",
            filetypes=[("Image files", "*.jpg *.jpeg *.png *.webp")],
        )
        if file_path:
            self.cover_var.set(file_path)

    def select_output(self):
        file_path = filedialog.asksaveasfilename(
            title="출력 파일 선택",
            defaultextension=".mp4",
            filetypes=[("MP4 Video", "*.mp4")],
        )
        if file_path:
            self.output_var.set(file_path)

    def start_job(self):
        url = self.url_var.get().strip()
        cover = self.cover_var.get().strip()
        output = self.output_var.get().strip()

        if not url:
            messagebox.showerror("오류", "플레이리스트 URL을 입력하세요.")
            return
        if not cover or not os.path.isfile(cover):
            messagebox.showerror("오류", "유효한 커버 이미지 파일을 선택하세요.")
            return
        if not output:
            messagebox.showerror("오류", "출력 파일 경로를 지정하세요.")
            return

        threading.Thread(target=self.run_pipeline, args=(url, cover, output), daemon=True).start()

    def run_pipeline(self, playlist_url: str, cover_path: str, output_path: str):
        tmp_dir = Path(tempfile.mkdtemp(prefix="playlist_video_"))
        audio_dir = tmp_dir / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)

        try:
            self.set_status("1/4 플레이리스트 정보 읽는 중...")
            entries = self.extract_playlist_entries(playlist_url)
            if not entries:
                raise RuntimeError("플레이리스트에서 다운로드 가능한 항목을 찾지 못했습니다.")

            self.set_status(f"2/4 음원 다운로드 중... ({len(entries)}개)")
            mp3_files = self.download_audio_entries(entries, audio_dir)
            if not mp3_files:
                raise RuntimeError("오디오 다운로드 결과가 비어 있습니다.")

            self.set_status("3/4 오디오 병합 중...")
            merged_audio = tmp_dir / "merged.mp3"
            self.concat_mp3s(mp3_files, merged_audio)

            self.set_status("4/4 영상 렌더링 중...")
            self.render_cover_video(cover_path, merged_audio, Path(output_path))

            self.set_status(f"완료: {output_path}")
            messagebox.showinfo("완료", f"영상 생성 완료\n{output_path}")
        except Exception as e:
            self.set_status(f"실패: {e}")
            messagebox.showerror("실패", str(e))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    @staticmethod
    def extract_playlist_entries(playlist_url: str):
        ydl_opts = {
            "quiet": True,
            "extract_flat": True,
            "skip_download": True,
            "noplaylist": False,
        }
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(playlist_url, download=False)

        entries = info.get("entries", []) if info else []
        urls = []
        for ent in entries:
            if not ent:
                continue
            if ent.get("url") and ent.get("ie_key"):
                urls.append(ent.get("url"))
            elif ent.get("webpage_url"):
                urls.append(ent.get("webpage_url"))
        return urls

    @staticmethod
    def download_audio_entries(entry_urls, audio_dir: Path):
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": str(audio_dir / "%(playlist_index)03d-%(title).80s.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }
            ],
        }

        mp3_files = []
        with YoutubeDL(ydl_opts) as ydl:
            for i, url in enumerate(entry_urls, start=1):
                ydl.download([url])

        mp3_files = sorted(audio_dir.glob("*.mp3"))
        return mp3_files

    @staticmethod
    def concat_mp3s(mp3_files, output_mp3: Path):
        if not shutil.which("ffmpeg"):
            raise RuntimeError("ffmpeg를 찾을 수 없습니다. 설치 후 PATH를 확인하세요.")

        list_file = output_mp3.parent / "concat_list.txt"
        with list_file.open("w", encoding="utf-8") as f:
            for mp3 in mp3_files:
                escaped = str(mp3).replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")

        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c",
            "copy",
            str(output_mp3),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    @staticmethod
    def render_cover_video(cover_path: str, audio_path: Path, output_path: Path):
        if not shutil.which("ffmpeg"):
            raise RuntimeError("ffmpeg를 찾을 수 없습니다. 설치 후 PATH를 확인하세요.")

        output_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            "ffmpeg",
            "-y",
            "-loop",
            "1",
            "-i",
            cover_path,
            "-i",
            str(audio_path),
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(output_path),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


if __name__ == "__main__":
    root = tk.Tk()
    app = PlaylistVideoApp(root)
    root.mainloop()
