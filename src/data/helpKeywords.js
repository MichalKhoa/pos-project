// Words a parent might use when asking for each lesson (see docs/plans/AI_HELPER_PLAN.md, Part A).
// Vietnamese only. Keys are lesson ids from helpLessons.js. The lesson title is added automatically.
// The matcher ignores accents and case, so write phrases the natural way with accents.
//
// DRAFT: machine-written, needs a native Vietnamese read. Add real phrases from the question log.
// Rules: a phrase belongs to one lesson only (a test checks it); several words beat one word;
// very common words ("hàng", "khách") are fine inside a phrase but weak alone.
export const HELP_KEYWORDS = {
  'sell-from-tile': [
    'bán hàng', 'bán một món', 'bán món hàng', 'bán hàng thường', 'khách mua hàng',
    'thêm món vào giỏ', 'chọn món', 'bấm vào món', 'chạm vào món', 'ô món hàng',
    'món có nút', 'thêm một cái nữa', 'khách mua một món'
  ],
  'sell-keypad-amount': [
    'món không có nút', 'món không có trên màn hình', 'hàng không có trong danh sách',
    'món không có trong danh sách', 'nhập giá', 'nhập số tiền', 'gõ giá', 'bàn phím số',
    'giá tự do', 'món lạ', 'món khác', 'hàng không có giá', 'tự nhập giá', 'mặt hàng tùy chọn',
    'bán món chưa có'
  ],
  'fix-cart': [
    'sửa giỏ hàng', 'sửa số lượng', 'đổi số lượng', 'bấm nhầm món', 'thêm nhầm món',
    'xóa món', 'bỏ món', 'bớt một món', 'xóa giỏ hàng', 'xóa sạch giỏ', 'xóa hết giỏ',
    'khôi phục giỏ hàng', 'lấy lại giỏ hàng', 'hoàn tác', 'giảm số lượng', 'tăng số lượng',
    'khách không lấy món này nữa', 'lỡ xóa giỏ'
  ],
  discount: [
    'giảm giá', 'bớt giá', 'bớt tiền', 'khách xin giảm', 'khách mặc cả', 'chiết khấu',
    'giảm phần trăm', 'giảm giá món', 'giảm giá cả đơn', 'bớt cho khách', 'khuyến mãi'
  ],
  'take-payment': [
    'thanh toán', 'trả tiền', 'khách trả tiền', 'tiền mặt', 'trả bằng thẻ', 'thanh toán thẻ',
    'tiền thối', 'thối lại', 'thối bao nhiêu', 'khách đưa tiền', 'tính tiền', 'chuyển khoản',
    'quét mã qr', 'thanh toán qr', 'trả một nửa tiền mặt', 'kết hợp tiền và thẻ'
  ],
  'receipt-print-or-skip': [
    'in hóa đơn', 'không in hóa đơn', 'khách không lấy hóa đơn', 'không cần hóa đơn',
    'bỏ qua in', 'hoàn tất không in', 'hoàn tất đơn', 'xong đơn', 'kết thúc đơn',
    'hoàn tất và in', 'in biên lai', 'không cần in'
  ],
  'receipt-reprint': [
    'in lại hóa đơn', 'in lại phiếu', 'hóa đơn cũ', 'khách xin lại hóa đơn',
    'khách cần hóa đơn', 'làm mất hóa đơn', 'xem hóa đơn cũ', 'xem lại hóa đơn',
    'lịch sử bán hàng', 'lịch sử', 'tìm hóa đơn', 'hóa đơn hôm qua'
  ],
  'park-cart': [
    'tạm giữ đơn', 'tạm giữ', 'tạm gác', 'khách đợi', 'cất đơn', 'giữ đơn', 'phục vụ khách khác',
    'khách quay lại lấy', 'khôi phục đơn', 'đơn tạm giữ', 'khách chạy đi lấy tiền',
    'khách quên ví', 'để đó một lát', 'lấy lại đơn', 'khách đợi chút'
  ],
  refund: [
    'khách trả hàng', 'trả hàng', 'trả lại hàng', 'hoàn tiền', 'hoàn trả', 'trả lại tiền',
    'hủy hóa đơn', 'hủy trả', 'đổi hàng', 'khách đổi hàng', 'khách đòi tiền lại', 'storno',
    'hoàn lại tiền', 'khách không muốn nữa', 'hàng bị lỗi', 'mang hàng lại'
  ],
  'cash-movement': [
    'ngăn kéo tiền', 'thu chi', 'nạp tiền két', 'rút tiền két', 'bỏ tiền vào két',
    'lấy tiền ra khỏi két', 'tiền lẻ đầu ngày', 'chi tiền', 'trả tiền nhà cung cấp',
    'mua đồ bằng tiền két', 'mở két', 'két tiền', 'nạp đầu ca', 'đổi tiền lẻ', 'mở ngăn kéo',
    'cất tiền vào két sắt'
  ],
  'end-of-day': [
    'cuối ngày', 'chốt ca', 'z chốt ca', 'z report', 'báo cáo z', 'tắt máy', 'đóng cửa',
    'đóng ca', 'hết ngày', 'kết thúc ca', 'đếm tiền cuối ngày', 'tổng kết ngày',
    'nghỉ bán', 'tắt máy tính', 'doanh thu hôm nay', 'thiếu tiền', 'thừa tiền', 'manko'
  ],
  'trouble-printer': [
    'máy in không in', 'máy in hỏng', 'không in được', 'máy in không chạy', 'hết giấy',
    'giấy in', 'máy in kẹt giấy', 'in không ra', 'máy in lỗi', 'không ra hóa đơn',
    'hóa đơn không ra', 'thay giấy', 'máy in tắt', 'máy in không ra giấy'
  ],
  'trouble-unsent': [
    'giao dịch chưa lưu', 'chưa lưu', 'chưa gửi', 'nút đỏ', 'số đỏ trên thanh', 'báo đỏ',
    'bị từ chối', 'đơn chưa gửi', 'thông báo đỏ', 'cảnh báo đỏ', 'đồng bộ', 'chưa đồng bộ',
    'mất mạng', 'không có mạng', 'mất internet'
  ],
  'trouble-card-terminal': [
    'máy quẹt thẻ không trả lời', 'máy quẹt thẻ', 'máy thẻ không chạy', 'máy thẻ lỗi',
    'quẹt thẻ không được', 'thẻ không được', 'thẻ bị lỗi', 'thẻ không qua', 'máy thẻ treo',
    'không quẹt được', 'xác nhận thẻ thủ công', 'khách quẹt thẻ rồi', 'thẻ bị từ chối'
  ],
  'trouble-wrong-sale': [
    'bán nhầm', 'tính nhầm', 'tính sai', 'bán sai', 'nhập sai giá', 'bấm nhầm thanh toán',
    'đã thanh toán nhầm', 'hóa đơn sai', 'làm sai đơn', 'sửa hóa đơn đã thanh toán', 'sai tiền'
  ],
  'trouble-locked': [
    'màn hình bị khóa', 'bị khóa', 'khóa màn hình', 'mở khóa', 'nhập mã pin', 'mã pin',
    'quên pin', 'quên mã', 'màn hình khóa'
  ],
  'trouble-text-size': [
    'chữ nhỏ', 'chữ nhỏ quá', 'chữ bé', 'không đọc được', 'khó đọc', 'phóng to chữ',
    'tăng cỡ chữ', 'cỡ chữ', 'chữ to hơn', 'chữ lớn', 'màn hình nhỏ', 'nhìn không rõ',
    'không thấy rõ', 'làm chữ to'
  ]
};
