# Literature Review & System Comparison

Recent research in Intelligent Transportation Systems (ITS) has shifted vehicle detection and traffic analytics from cloud servers to embedded edge nodes to reduce bandwidth, latency, and video-privacy exposure. Below is a review of five foundational and recent (2022–2024) peer-reviewed works and how this project compares with them.

---

## 1. Key Literature

1. **Zhang et al. (2022) — Multi-Object Tracking Foundation**  
   Y. Zhang, P. Sun, Y. Jiang, D. Yu, F. Weng, Z. Yuan, P. Luo, W. Liu, and X. Wang, *"ByteTrack: Multi-Object Tracking by Associating Every Detection Box,"* *European Conference on Computer Vision (ECCV)*, 2022 (DOI: [10.48550/arXiv.2110.06864](https://doi.org/10.48550/arXiv.2110.06864)).  
   - **Contribution:** Replaces appearance-ReID overhead with a two-stage IoU/Kalman association scheme that retains low-confidence detections to recover occluded targets.  
   - **Relevance:** Forms the tracking backbone in our pipeline (`tracker="bytetrack.yaml"`), enabling real-time multi-vehicle ID assignment on the Jetson Orin Nano without running a separate deep ReID network.

2. **Elmanaa et al. (2023) — Jetson Edge Vehicle Counting**  
   I. Elmanaa, M. A. Sabri, Y. Abouch, and A. Aarab, *"Efficient Roundabout Supervision: Real-Time Vehicle Detection and Tracking on Nvidia Jetson Nano,"* *Applied Sciences* (MDPI), vol. 13, no. 13, art. 7416, 2023 (DOI: [10.3390/app13137416](https://doi.org/10.3390/app13137416)).  
   - **Contribution:** Deploys `YOLOv7-tiny` paired with `DeepSORT` on an NVIDIA Jetson Nano to classify and count roundabout traffic (cars, trucks, buses, motorcycles) directly on the edge.  
   - **Relevance:** Demonstrates the feasibility of embedded Jetson vehicle counting, while highlighting the computational overhead of DeepSORT's appearance feature extractor on earlier-generation Jetson hardware.

3. **Barbuto et al. (2023) — Edge-Intelligence Traffic Architecture**  
   V. Barbuto, C. Savaglio, R. Minerva, N. Crespi, and G. Fortino, *"Towards an Edge Intelligence-based Traffic Monitoring System,"* *2023 IEEE International Conference on Systems, Man, and Cybernetics (SMC)*, 2023 (DOI: [10.1109/SMC53992.2023.10393907](https://doi.org/10.1109/SMC53992.2023.10393907)).  
   - **Contribution:** Proposes shifting video analytics from cloud data centers to roadside edge nodes so raw camera streams remain local and only compact metadata/events traverse the network.  
   - **Relevance:** Aligns directly with our privacy-preserving architecture, where raw `.mp4` processing stays on the Jetson Orin Nano and only structured JSON detections, counts, and congestion events are sent to FastAPI/PostgreSQL.

4. **You et al. (2024) — Improved YOLOv8 + ByteTrack for Vehicles**  
   L. You, Y. Chen, C. Xiao, C. Sun, and R. Li, *"Multi-Object Vehicle Detection and Tracking Algorithm Based on Improved YOLOv8 and ByteTrack,"* *Electronics* (MDPI), vol. 13, no. 15, art. 3033, 2024 (DOI: [10.3390/electronics13153033](https://doi.org/10.3390/electronics13153033)).  
   - **Contribution:** Modifies YOLOv8 feature fusion and pairs it with ByteTrack to reduce missed detections and identity switches in complex multi-scale traffic scenes.  
   - **Relevance:** Explains the exact failure mode we observed on dense urban footage (`video_1.mp4`), where standard `YOLOv8 + ByteTrack` experienced ID switches under heavy bus occlusion.

5. **Wang & Mariano (2024) — YOLOv8s + ByteTrack Tracking Framework**  
   Y. Wang and V. Y. Mariano, *"A Multi Object Tracking Framework Based on YOLOv8s and Bytetrack Algorithm,"* *IEEE Access*, 2024 (DOI: [10.1109/ACCESS.2024.3450370](https://doi.org/10.1109/ACCESS.2024.3450370)).  
   - **Contribution:** Evaluates `YOLOv8s` coupled with ByteTrack for multi-object tracking stability and accuracy in challenging multi-target scenes.  
   - **Relevance:** Directly parallels our two-model comparison (`YOLOv8n` vs. `YOLOv8s`), confirming that `YOLOv8s` raises detection recall (`91.7%` vs. `87.5%` on `video_2.mp4`) at the cost of higher tracking compute on dense frames.

---

## 2. Comparison With Our System

| Dimension | Elmanaa et al. (2023) | Barbuto et al. (2023) | You et al. (2024) | Wang & Mariano (2024) | **Our System (Group 2)** |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Edge Hardware** | Jetson Nano | Edge Intelligence Node | Workstation GPU | Workstation GPU | **Jetson Orin Nano (CUDA)** |
| **Detector** | YOLOv7-tiny | Edge CV / DNN | Improved YOLOv8 | YOLOv8s | **YOLOv8n & YOLOv8s (configurable)** |
| **Tracker** | DeepSORT | Edge tracking | ByteTrack | ByteTrack | **ByteTrack** |
| **Measured Speed** | Real-time on Jetson Nano | Low-latency edge | High GPU FPS | GPU benchmark | **33.24–44.10 FPS (`YOLOv8n`), 24.00–44.10 FPS (`YOLOv8s`)** |
| **Privacy (No Cloud Video)** | Yes (local edge) | Yes (core goal) | Offline video | Offline video | **Yes (local inference; JSON-only ingest)** |
| **Relational DBMS & Views** | Not included | System-level focus | Not included | Not included | **PostgreSQL 16 (7 tables, 2 SQL views)** |
| **Dynamic Rules & Web UI** | Local output only | Monitoring architecture | Vision metrics only | Vision metrics only | **FastAPI + React Dashboard + Live Settings + CSV** |

### Summary of Strengths & Gaps vs. Literature
- **What our system adds beyond vision-only papers:** While Elmanaa et al. (2023), You et al. (2024), and Wang & Mariano (2024) stop at detection/tracking metrics on a standalone video, our project delivers a **complete end-to-end DBMS pipeline**: normalized PostgreSQL tables (`cameras`, `video_sources`, `analysis_sessions`, `vehicle_detections`, `vehicle_counts`, `congestion_events`, `system_settings`), analytical views, live rule feedback from DB to Edge AI, and an interactive React dashboard.
- **Where literature points to our next optimization:** Unlike TensorRT-quantized pipelines or custom attention backbones (You et al., 2024), our current system runs unquantized PyTorch `.pt` weights on the Jetson Orin Nano. Exporting to **TensorRT FP16** and tuning ByteTrack occlusion buffering (or BoT-SORT) are the clear next steps to raise dense-scene `YOLOv8s` tracking above 30 FPS and cut ID switches.
