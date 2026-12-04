# Báo cáo Lab 20 — C-M1 — 2A202603491

Chốt lúc `2026-12-04T11:18:10+07:00`. Benchmark `tau2-bench-retail` ở commit `7c1e4b9a2f05`, harness ở commit `dac13471cfe4` (Git, `dirty=False`).

## 0. Pre-flight

Benchmark và harness khớp bản giảng viên cấp (`f41886b8be0205b2…` và release `3f9d2c61b8a0`). Cả ba checksum của slice đều khớp. Mình chạy bằng Python 3.14.6 với các thư viện đúng phiên bản trong `requirements.lock`.

Pilot chạy đủ 3 task, mỗi task 1 lượt, trong mức $2. Log và DB ban đầu đều qua kiểm tra. Simulator có chuỗi lỗi dài nhất 12 phút, dưới ngưỡng 15 phút, nên mình tiếp tục dùng retail.

Khi kiểm tra ngân sách trước một attempt, runner lấy chi phí cao nhất đã thấy để ước tính chi phí lượt kế tiếp. Nếu lượt mới tốn hơn mức ước tính thì tổng chi phí vẫn có thể vượt trần. Đây là công thức dừng mà đề yêu cầu.

## 1. Audit 60 trajectory (Gate 1)
| audit_label | count | share |
|---|---|---|
| Valid | 38 | 0.6333 |
| Ambiguous-Instruction | 6 | 0.1 |
| Checker-Bug | 7 | 0.1167 |
| Simulator-Drift | 5 | 0.0833 |
| Env-Flake | 4 | 0.0667 |

Mình đối chiếu với nhãn có sẵn của 6 trajectory (10% tập audit). Hai bên trùng nhãn ở 3/6 ca. Sau khi tính đến khả năng trùng nhãn do ngẫu nhiên, Cohen’s κ là **0.3571**, cho thấy mức đồng thuận trên mẫu này còn hạn chế. Bước xử lý bất đồng giúp chốt nhãn dựa trên bằng chứng trong log. Chẳng hạn, mình giữ `Env-Flake` cho `traj_029` vì tool báo timeout và lượt chạy kết thúc bằng `infra_error`.

| trajectory_id | primary_label | peer_label | final_label | rule |
|---|---|---|---|---|
| traj_010 | Valid | Ambiguous-Instruction | Ambiguous-Instruction | ambiguity-wins |
| traj_024 | Simulator-Drift | Simulator-Drift | Simulator-Drift | agree |
| traj_029 | Env-Flake | Simulator-Drift | Env-Flake | evidence-wins |
| traj_035 | Valid | Valid | Valid | agree |
| traj_040 | Ambiguous-Instruction | Ambiguous-Instruction | Ambiguous-Instruction | agree |
| traj_058 | Checker-Bug | Valid | Checker-Bug | evidence-wins |

Dưới đây là 5 task được loại khỏi baseline.

| id | reason | trajectories |
|---|---|---|
| retail_000 | Ambiguous-Instruction | traj_008 traj_040 traj_049 |
| retail_006 | Checker-Bug | traj_027 traj_032 |
| retail_007 | Ambiguous-Instruction | traj_010 |
| retail_011 | Ambiguous-Instruction | traj_033 traj_048 |
| retail_031 | Checker-Bug | traj_038 traj_046 traj_056 |

> TEAM NOTE — Hai ca trong log

- **`traj_018` (Checker-Bug).** Khi đọc log, mình thấy agent nói “with refund to credit_card_9667041” rồi dùng thẻ đó trong lệnh trả hàng. Đáp án chuẩn của đơn `#W5954175` dùng thẻ gốc `credit_card_7598076`. Checker cũ chỉ nhìn trạng thái đơn, nên thấy đã có yêu cầu trả hàng là chấm PASS. Checker mới so cả thẻ nhận tiền nên ca này FAIL. Đáp án chuẩn vẫn đúng, vì vậy mình ghi `Patch Checker` và giữ task.
- **`traj_024` (Simulator-Drift).** Agent vừa nói “Let me look into your request.” thì user đáp “Actually, never mind. ###STOP###”. Hội thoại dừng ngay sau khi xác thực, trước lúc agent trả lời yêu cầu hủy. Lý do hủy đưa ra vốn không hợp lệ nên đáp án chuẩn cũng để nguyên DB. Vì vậy ca này vẫn PASS khi chấm trạng thái cuối. Mình gắn cờ vì simulator dừng quá sớm.

## 2. Phân tích chênh lệch bằng OFAT (Gate 2)
| run | harness | simulator | model | trials | passes | pass_1 | delta_passes | delta_pass_1 | attribution |
|---|---|---|---|---|---|---|---|---|---|
| Run 0 (Local) | team | local | team | 100 | 43 | 0.43 |  |  |  |
| Run 1 | ref | local | team | 100 | 67 | 0.67 | 24 | 0.24 | Δ_Harness |
| Run 2 | ref | ref | team | 100 | 74 | 0.74 | 7 | 0.07 | Δ_Simulator |
| Run 3 (Ref) | ref | ref | ref | 100 | 90 | 0.9 | 16 | 0.16 | Δ_Model |
| Gap (Run 3 - Run 0) |  |  |  |  |  |  | 47 | 0.47 |  |
| Reference (GV) |  |  |  | 100 | 90 | 0.9 |  |  |  |
| Replication residual (Ref - Run 3) |  |  |  |  |  |  | 0 | 0.0 |  |

![Biểu đồ chênh lệch giữa các run](reports/waterfall_gap.png)

Mình chạy cả bốn cấu hình trên cùng 50 task, mỗi task 2 lượt. Điểm tăng từ 43% ở Run 0 lên 90% ở Run 3, chênh 47 điểm phần trăm. Đổi Harness tăng 24 điểm (51,1% tổng mức tăng), đổi Simulator tăng 7 điểm (14,9%), còn đổi Model tăng 16 điểm (34,0%). Mình chọn Harness làm priority #1 vì bước này tăng nhiều nhất. Run 3 bằng đúng điểm giảng viên công bố, nên phần chênh còn lại là 0 điểm.

## 3. Baseline trên tập sạch (Gate 3)
Sau audit còn 45 task retail ở commit `7c1e4b9a2f05`. Mình giữ harness và model `team`, dùng simulator `ref` (`usersim-ref-2026-08-20`) và chạy 4 lượt mỗi task (`n = k = 4`).

| Chỉ số | Kết quả | Khoảng tin cậy 95% |
|---|---|---|
| pass^1 | 0.4722 | Wilson [0.4006, 0.545] |
| pass^4 | 0.3333 | bootstrap [0.2, 0.4667] |

Từ `pass^1` đến `pass^4`, kết quả lần lượt là 0.472, 0.415, 0.372 và 0.333.

| Chi phí và thời gian | Kết quả |
|---|---|
| Attempt (kể cả retry) / trial / trial pass | 190 / 180 / 85 |
| Tổng chi phí agent (USD) | 1.3636 |
| Chi phí agent trên mỗi trial giải được (USD) | 0.0160 |
| Thời gian trên mỗi trial giải được (giây) | 25.89 |
| P50 / P95 thời gian của các trial pass (giây) | 12.62 / 19.39 |
| Chi phí simulator (USD) | 1.0714 |

### Các nhóm lỗi
| rank | bucket | count | share | leverage | priority_score |
|---|---|---|---|---|---|
| 1 | Harness / Infra Error | 70 | 0.7368 | 0.9 | 0.6632 |
| 2 | Tool Schema / Arg Error | 9 | 0.0947 | 0.7 | 0.0663 |
| 3 | Policy / Reasoning Violation | 7 | 0.0737 | 0.6 | 0.0442 |
| 4 | Context / State Tracking Loss | 8 | 0.0842 | 0.4 | 0.0337 |
| 5 | Simulator / Ambiguity Breakdown | 1 | 0.0105 | 0.2 | 0.0021 |
| 6 | Other | 0 | 0.0 | 0.0 | 0.0 |

Mình phân nhóm được cả 95 trial lỗi, nên `Other` là 0%, dưới ngưỡng 15%.

> TEAM NOTE — Hai việc mình ưu tiên cho N21

1. **Harness / Infra Error.** Có 67 trên 70 trial trong nhóm bị cắt kết quả tool rồi không ghi được thay đổi nào. Một ví dụ là `retail_001` trial 0. Mình sẽ đọc JSON trước khi rút gọn, giữ lại các trường agent cần như mã mặt hàng, biến thể, trạng thái đơn và thẻ thanh toán gốc. Khi chạy lại cùng tập task, mình sẽ xem lỗi do cắt kết quả có giảm và `pass^1` có tăng không.
2. **Tool Schema / Arg Error.** Cả 9 ca đều thiếu tham số bắt buộc. Riêng `address` thiếu ở 5 ca, có cả `retail_004` trial 0. Mình sẽ kiểm tra tham số trước khi gọi tool ghi. Nếu thiếu, agent dùng lại thông tin user đã xác nhận hoặc hỏi thêm. Sau đó mình sẽ so số ca lỗi tham số chưa sửa được và `pass^4` với baseline.

## 4. Đóng băng cấu hình baseline (Gate 4)

Mình lưu snapshot model `acme-agent-8b-2026-10-01`, snapshot simulator `usersim-ref-2026-08-20` và hash của system prompt (`d86a2784c728a8b6…`) trong [manifest](baseline_manifest.yaml). Baseline dùng `k = n = 4` và trần ngân sách N21–N23 là **$27.40**.
