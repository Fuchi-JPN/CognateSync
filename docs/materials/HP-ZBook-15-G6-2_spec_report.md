# **PC仕様書 - HP-ZBook-15-G6-2**

**ホスト名**: HP-ZBook-15-G6-2
**IPアドレス**: 192.0.2.30
**更新日**: 2026/09/16

**メーカー**: HP
**機種名**: HP ZBook 15 G6

## **ハードウェア構成**

### **CPU**

* **モデル**: 	Intel(R) Core(TM) i7-9750H CPU @ 2.60GHz
* **コア数**: 6コア / 12スレッド
* **最大クロック**: 800MHz
* **評価**: (自動生成) コア数 6。LLMのデータ前処理や推論のCPUオフロードにはコア数が重要です。

### **メモリ**

* **総容量**: 78.3GB RAM
* **メモリモジュール**:
  * **モジュール 1**: 8GB DDR4 2667 MT/s (Hynix/Hyundai HMA81GS6CJR8N-VK    )
  * **モジュール 2**: 8GB DDR4 2667 MT/s (Hynix/Hyundai HMA81GS6CJR8N-VK    )
  * **モジュール 3**: 32GB DDR4 2667 MT/s ( CMSX64GX4M2A3200C22)
  * **モジュール 4**: 32GB DDR4 2667 MT/s ( CMSX64GX4M2A3200C22)
* **評価**: 大規模モデルの推論や学習に十分な容量があります。

### **GPU**

#### **GPU Failed to initialize NVML: Driver/library version mismatch: **

* **VRAM**: GB ( MiB)
* **バスID**: 
* **定格電力**: W (Power Limit)
* **用途**: ディスプレイ出力、または小規模モデル（量子化必須）の推論用。学習には不向き。

#### **GPU NVML library version: 580.173: **

* **VRAM**: GB ( MiB)
* **バスID**: 
* **定格電力**: W (Power Limit)
* **用途**: ディスプレイ出力、または小規模モデル（量子化必須）の推論用。学習には不向き。

### **ストレージ**

#### **ドライブ (sda): SSD**
* **モデル**: Fanxiang S101 1TB
* **総容量**: 953.9G
* **パーティション情報**:
  * **└─sda1**: (未マウント) 953.9G ext4
* **用途**: (自動生成: マウントポイントに基づき記述してください)

#### **ドライブ (nvme1n1): NVMe SSD**
* **モデル**: SAMSUNG MZVLB512HBJQ-000H1
* **総容量**: 476.9G
* **パーティション情報**:
  * **├─nvme1n1p1**: (未マウント) 100M vfat
  * **├─nvme1n1p2**: (未マウント) 16M 
  * **├─nvme1n1p3**: (未マウント) 476.2G ntfs
  * **└─nvme1n1p4**: (未マウント) 685M ntfs
* **用途**: (自動生成: マウントポイントに基づき記述してください)

#### **ドライブ (nvme0n1): NVMe SSD**
* **モデル**: FIKWOT FN955 4TB
* **総容量**: 3.6T
* **パーティション情報**:
  * **├─nvme0n1p1**: (未マウント) 16M 
  * **├─nvme0n1p2**: /boot/efi (vfat) - 使用量: 6.2M / 1.1G (1%)
  * **└─nvme0n1p3**: / (ext4) - 使用量: 1.5T / 3.6T (43%)
* **用途**: (自動生成: マウントポイントに基づき記述してください)

---

## **ソフトウェア環境**

### **オペレーティングシステム**
* **OS**: Ubuntu 24.04.5 LTS

### **CUDA環境**
* **CUDAバージョン**: 
* **NVIDIAドライババージョン**: Failed to initialize NVML: Driver/library version mismatch

### **必須ソフトウェア確認**
1. Python環境：
   * Python 3.12.3 (システム標準)
   * 仮想環境の使用を推奨 (python3 -m venv llm_env)
2. パッケージ管理：
   * pip 24.0
3. ライブラリ状況 (システム全体):
   * (注: 仮想環境内のライブラリは別途確認が必要です)
### **AppImageアプリケーション**

* **AppImageディレクトリ**: /home/user/AppImages
* **ユーザー**: user

#### **LM-Studio**
* **ファイル名**: lmstudio.appimage
* **パス**: /home/user/AppImages/lmstudio.appimage
* **サイズ**: 1.1G
* **ステータス**: 実行可能
* **バージョン**: 0.4.19+2
* **説明**: Use the chat UI or local server to experiment and develop with local LLMs.

#### **Obsidian**
* **ファイル名**: obsidian.appimage
* **パス**: /home/user/AppImages/obsidian.appimage
* **サイズ**: 120M
* **ステータス**: 実行可能
* **バージョン**: 1.10.3
* **説明**: Obsidian

#### **Chatbox**
* **ファイル名**: chatbox.appimage
* **パス**: /home/user/AppImages/chatbox.appimage
* **サイズ**: 117M
* **ステータス**: 実行可能
* **バージョン**: 1.17.1
* **説明**: A desktop client for multiple cutting-edge AI models

---

## **詳細システム情報 (自動収集追加分)**

### **CPU命令セットサポート**
* **AVX/FMA**: `avx avx2 fma sse sse2 sse3 sse4_1 sse4_2`
* **評価**: AVX2/FMAがあれば、CPU推論や前処理も比較的高速に行えます。

### **コンパイラ・開発環境**
* **GCC**: `gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0`
* **NVCC**: `12.0 V12.0.140`
* **評価**: ソースコードからのビルド（FlashAttention等）時に参照されます。

### **Python主要ライブラリ (仮想環境ごと)**

* **仮想環境**: /home/user/src/local_llm_coding_benchmark/03_library_api/.venv
  * 主要ライブラリはインストールされていません

* **仮想環境**: /home/user/src/janpara/.venv
  * 主要ライブラリはインストールされていません

* **仮想環境**: /home/user/src/Rogue2.Official-master/python/venv
  * 主要ライブラリはインストールされていません

* **仮想環境**: /home/user/src/yrealtime/venv
  * 主要ライブラリはインストールされていません

* **仮想環境**: /home/user/src/tapo/venv
  * 主要ライブラリはインストールされていません

* **仮想環境**: /home/user/src/danbooru/venv
```
numpy                    2.3.2
pandas                   2.3.2
scikit-learn             1.7.1
sentence-transformers    5.1.0
torch                    2.8.0
transformers             4.56.0
```

* **仮想環境**: /home/user/src/kakehashi/.venv
  * 主要ライブラリはインストールされていません

* **グローバル環境**
  * 主要ライブラリはインストールされていません

### **ストレージ接続規格**
```
NAME          SIZE TRAN   MODEL
sda         953.9G sata   Fanxiang S101 1TB
└─sda1      953.9G        
nvme1n1     476.9G nvme   SAMSUNG MZVLB512HBJQ-000H1
├─nvme1n1p1   100M nvme   
├─nvme1n1p2    16M nvme   
├─nvme1n1p3 476.2G nvme   
└─nvme1n1p4   685M nvme   
nvme0n1       3.6T nvme   FIKWOT FN955 4TB
├─nvme0n1p1    16M nvme   
├─nvme0n1p2     1G nvme   
└─nvme0n1p3   3.6T nvme   
```
* **TRAN**: nvme (高速) か sata (低速) かの区別。

### **NVMe SSD 詳細リンク速度**
```
		LnkCap:	Port #2, Speed 8GT/s, Width x16, ASPM L0s L1, Exit Latency L0s <256ns, L1 <8us
		LnkSta:	Speed 2.5GT/s, Width x16
		LnkCap:	Port #17, Speed 8GT/s, Width x4, ASPM L1, Exit Latency L1 <16us
		LnkSta:	Speed 8GT/s, Width x4
		LnkCap:	Port #3, Speed 8GT/s, Width x1, ASPM L1, Exit Latency L1 <16us
		LnkSta:	Speed 5GT/s, Width x1
		LnkCap:	Port #5, Speed 8GT/s, Width x4, ASPM L1, Exit Latency L1 <16us
		LnkSta:	Speed 8GT/s, Width x4
		LnkCap:	Port #9, Speed 8GT/s, Width x4, ASPM L1, Exit Latency L1 <16us
		LnkSta:	Speed 8GT/s, Width x4
		LnkCap:	Port #14, Speed 8GT/s, Width x1, ASPM L1, Exit Latency L1 <16us
		LnkSta:	Speed 5GT/s, Width x1
		LnkCap:	Port #0, Speed 8GT/s, Width x16, ASPM L0s L1, Exit Latency L0s <512ns, L1 <16us
		LnkSta:	Speed 2.5GT/s (downgraded), Width x16
		LnkCap:	Port #0, Speed 8GT/s, Width x16, ASPM L0s L1, Exit Latency L0s <512ns, L1 <4us
		LnkSta:	Speed 2.5GT/s (downgraded), Width x16
02:00.0 Non-Volatile memory controller: MAXIO Technology (Hangzhou) Ltd. NVMe SSD Controller MAP1602 (DRAM-less) (rev 01) (prog-if 02 [NVM Express])
		LnkCap:	Port #0, Speed 16GT/s, Width x4, ASPM not supported
		LnkSta:	Speed 8GT/s (downgraded), Width x4
		LnkCap:	Port #0, Speed 5GT/s, Width x1, ASPM L0s L1, Exit Latency L0s unlimited, L1 <64us
		LnkSta:	Speed 5GT/s, Width x1
		LnkCap:	Port #0, Speed 8GT/s, Width x4, ASPM L1, Exit Latency L1 <2us
		LnkSta:	Speed 8GT/s, Width x4
		LnkCap:	Port #0, Speed 2.5GT/s, Width x4, ASPM L1, Exit Latency L1 <1us
		LnkSta:	Speed 2.5GT/s, Width x4
		LnkCap:	Port #1, Speed 2.5GT/s, Width x4, ASPM L1, Exit Latency L1 <1us
		LnkSta:	Speed 2.5GT/s, Width x4
		LnkCap:	Port #2, Speed 2.5GT/s, Width x4, ASPM L1, Exit Latency L1 <1us
		LnkSta:	Speed 2.5GT/s, Width x4
		LnkCap:	Port #4, Speed 2.5GT/s, Width x4, ASPM L1, Exit Latency L1 <1us
		LnkSta:	Speed 2.5GT/s, Width x4
		LnkCap:	Port #0, Speed 2.5GT/s, Width x4, ASPM L1, Exit Latency L1 <1us
		LnkSta:	Speed 2.5GT/s, Width x4
		LnkCap:	Port #0, Speed 2.5GT/s, Width x4, ASPM L1, Exit Latency L1 <1us
		LnkSta:	Speed 2.5GT/s, Width x4
70:00.0 Non-Volatile memory controller: Samsung Electronics Co Ltd NVMe SSD Controller SM981/PM981/PM983 (prog-if 02 [NVM Express])
		LnkCap:	Port #0, Speed 8GT/s, Width x4, ASPM L1, Exit Latency L1 <64us
		LnkSta:	Speed 8GT/s, Width x4
		LnkCap:	Port #0, Speed 5GT/s, Width x1, ASPM L1, Exit Latency L1 <8us
		LnkSta:	Speed 5GT/s, Width x1
```
* **LnkSta Speed**: 8GT/s = Gen3, 16GT/s = Gen4

### **Docker環境**
* **Docker**: Docker version 29.8.0, build 88096ef
* **NVIDIA Runtime**: 無効/エラー (要確認)

---

## **サービス稼動状況**

### **有効化されたサービス (/home/配下のみ)**

* **llama-embedding.service**
  * **ステータス**: active
  * **実行コマンド**: /home/user/src/llama.cpp/build/bin/llama-server ; argv[]=/home/user/src/llama.cpp/build/bin/llama-server -m /home/user/models/Qwen3-Embedding-8B-iq3_m.gguf --embeddings --ctx-size 2048 --n-gpu-layers 12 --threads 4 --port 8080 --pooling mean --host 0.0.0.0 ; ignore_errors=no ; start_time=[n/a] ; stop_time=[n/a] ; pid=0 ; code=(null) ; status=0/0 

---

## **nvidia-smi 出力分析**

```
Failed to initialize NVML: Driver/library version mismatch
NVML library version: 580.173
```

### **分析結果 (自動生成)**
現在のGPUステータス詳細は上記の通りです。LLMプロセス実行時は `GPU-Util` と `Memory-Usage` に注目してください。

## **推奨事項 (自動生成)**
1. **GPU選択**
   * 学習・推論には **GPU NVML library version: 580.173** をメインで使用することを推奨します。
   * 指定コマンド例: `export CUDA_VISIBLE_DEVICES=NVML library version: 580.173`
2. **ストレージ**
   * モデルファイル(GGUF/SafeTensors)は読み込み速度の速いNVMe SSD上に配置してください。
