import type { DatasetDescriptor } from './types/dataset.js';
import type { Project } from './types/project.js';
export interface PreflightReason {code:string; field:string; count?:number; column?:string}
export interface CsvPreflight {
  schema_version:number; dataset_hash:string; target:string; task:string; features:string[];
  rows:number; columns:Array<{name:string;missing:number}>; target_missing:number;
  class_counts:Record<string,number>; explicit_splits:boolean;
  split_counts:Record<string,number>|null; warnings:PreflightReason[]; errors:PreflightReason[];
}
export function csvCheckKey(project: Project, dataset: DatasetDescriptor, scope: string, id: string) {
  return JSON.stringify([scope,id,dataset.id,dataset.hash,project.task,project.classes,project.data,project.training.seed]);
}
export const preflightText: Record<string,[string,string]> = {
  TARGET_MISSING:['Chọn cột nhãn có đủ đáp án cho mọi dòng.','Choose a target column with an answer for every row.'],
  CLASS_COUNT:['Phân loại cần ít nhất hai lớp và số lớp cấu hình phải khớp dữ liệu.','Classification needs at least two classes and a matching class count.'],
  FEATURE_MISSING:['Chọn lại các cột đặc trưng đang tồn tại.','Select feature columns that exist.'],
  EMPTY_FEATURES:['Giữ ít nhất một đặc trưng ngoài cột nhãn.','Keep at least one feature besides the target.'],
  INVALID_TARGET:['Nhãn hồi quy phải là số.','Regression targets must be numeric.'],
  NONFINITE_TARGET:['Nhãn hồi quy phải là số hữu hạn.','Regression targets must be finite.'],
  REGRESSION_VALIDATION_SAMPLES:['Tập validation cần ít nhất hai dòng để tính R². Thêm dữ liệu hoặc tăng tỷ lệ validation trước khi huấn luyện.','Validation needs at least two rows to compute R². Add data or increase the validation fraction before training.'],
  REGRESSION_TEST_SAMPLES:['Tập test chưa đủ hai dòng để tính R². Thêm dữ liệu hoặc điều chỉnh cách chia trước khi đánh giá test. Chưa đánh giá test ở bước này.','Test needs at least two rows to compute R². Add data or adjust the split before evaluating test. Test has not been evaluated in this check.'],
  FEATURE_MISSING_VALUES:['Ô đặc trưng trống sẽ được xử lý bởi bước điền thiếu đã cấu hình.','Missing feature values use the configured imputation step.'],
  DUPLICATE_FEATURES:['Đặc trưng trùng có thể làm điểm cao giả nếu nằm ở các tập khác nhau.','Repeated features across splits can inflate scores.'],
  IMBALANCE:['Lớp ít mẫu có thể bị accuracy bỏ qua. Xem thêm macro-F1.','Accuracy can overlook rare classes. Also inspect macro-F1.'],
};
