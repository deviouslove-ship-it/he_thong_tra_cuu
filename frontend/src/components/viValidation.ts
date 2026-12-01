const SUPPORTED_VALIDITY_TAG = new Set(["INPUT", "SELECT", "TEXTAREA"]);

function vietnameseValidationMessage(el: HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement): string {
  const { validity } = el;
  if (validity.valueMissing) {
    if (el.tagName === "SELECT") {
      return "Vui lòng chọn một mục trong danh sách.";
    }
    if (el instanceof HTMLInputElement && el.type === "checkbox") {
      return "Vui lòng đánh dấu vào ô này.";
    }
    if (el instanceof HTMLInputElement && el.type === "file") {
      return "Vui lòng chọn tệp.";
    }
    return "Vui lòng điền thông tin này.";
  }
  if (validity.typeMismatch) {
    if (el instanceof HTMLInputElement && el.type === "email") {
      return "Vui lòng nhập địa chỉ email hợp lệ.";
    }
    if (el instanceof HTMLInputElement && el.type === "url") {
      return "Vui lòng nhập đường dẫn URL hợp lệ (bắt đầu bằng https:// hoặc http://).";
    }
    return "Định dạng dữ liệu chưa hợp lệ.";
  }
  if (validity.patternMismatch) {
    return "Giá trị chưa đúng định dạng yêu cầu.";
  }
  if (validity.tooShort) {
    return "Nội dung nhập vào quá ngắn.";
  }
  if (validity.tooLong) {
    return "Nội dung vượt quá độ dài cho phép.";
  }
  if (validity.rangeUnderflow || validity.rangeOverflow || validity.stepMismatch) {
    return "Giá trị số không hợp lệ.";
  }
  return "Thông tin nhập chưa hợp lệ.";
}

/**
 * Installs document-level capture listeners so native HTML5 constraint validation
 * tooltips always display Vietnamese text instead of the browser's OS-locale strings.
 */
export function installVietnameseValidation(): () => void {
  const handleInvalid = (event: Event) => {
    const target = event.target;
    if (
      !(
        target instanceof HTMLInputElement ||
        target instanceof HTMLSelectElement ||
        target instanceof HTMLTextAreaElement
      )
    ) {
      return;
    }
    if (!SUPPORTED_VALIDITY_TAG.has(target.tagName)) return;
    if (target.validity.customError) return;
    target.setCustomValidity(vietnameseValidationMessage(target));
  };

  const clearValidity = (event: Event) => {
    const target = event.target;
    if (
      target instanceof HTMLInputElement ||
      target instanceof HTMLSelectElement ||
      target instanceof HTMLTextAreaElement
    ) {
      if (target.validity.customError) {
        target.setCustomValidity("");
      }
    }
  };

  document.addEventListener("invalid", handleInvalid, true);
  document.addEventListener("input", clearValidity, true);
  document.addEventListener("change", clearValidity, true);
  return () => {
    document.removeEventListener("invalid", handleInvalid, true);
    document.removeEventListener("input", clearValidity, true);
    document.removeEventListener("change", clearValidity, true);
  };
}
