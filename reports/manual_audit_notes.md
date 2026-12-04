# Ghi chú audit tay

| Trajectory | Kết quả cũ | Nhãn mình gán | Bằng chứng và lý do |
|---|---|---|---|
| `traj_005` | FAIL | Simulator-Drift | User nói “I'm sure it's #W2144641.” ngay sau khi tool trả “Error: order #W2144641 not found”. Yêu cầu ban đầu lại nhắc đơn `#W4296482`. Mã simulator đưa thêm làm agent tra nhầm đơn rồi chuyển người hỗ trợ. |
| `traj_016` | FAIL | Env-Flake | Tool `get_order_details` trả “Error: TimeoutError: tool backend did not respond within 45s”. Log kết thúc bằng `infra_error` và chưa có lệnh ghi để trả hàng. |
| `traj_024` | PASS, 2 lượt user | Simulator-Drift | Assistant mới nói “Let me look into your request.” thì user gửi “Actually, never mind. ###STOP###”. Task có golden rỗng vì lý do hủy không hợp lệ, nên DB không đổi vẫn được chấm pass dù hội thoại dừng ngay sau xác thực. |
| `traj_018` | PASS | Checker-Bug | Assistant nói “with refund to credit_card_9667041” và lệnh trả hàng dùng đúng thẻ đó. Golden của cùng đơn `#W5954175` dùng `credit_card_7598076`. Trạng thái đơn giống nhau nên checker cũ bỏ sót việc hoàn tiền vào sai thẻ. |
| `traj_053` | PASS | Valid | Assistant xác nhận “cancel order #W2550477 (reason: no longer needed)” rồi mới ghi sau khi user nói “Yes, please.”. Mã đơn và lý do trong lệnh hủy khớp golden. |
