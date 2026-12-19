export type HelpScreen='data'|'training'|'evaluation'|'setup'|'other';
export type HelpId='target'|'features'|'missing-inputs'|'duplicates'|'imbalance'|'waiting'|'comparison'|'backup';
export function classMinorityRatio(task: string | undefined, counts: Record<string, number> | undefined): number | undefined {
  if (task !== 'classification' || !counts) return undefined;
  let minimum = Infinity, maximum = 0, classes = 0;
  for (const count of Object.values(counts)) {
    minimum = Math.min(minimum, count);
    maximum = Math.max(maximum, count);
    classes++;
  }
  return classes >= 2 && maximum > 0 ? minimum / maximum : undefined;
}
export interface HelpFacts {
  screen:HelpScreen; task?:string; loading?:boolean; targetExists?:boolean; targetMissing?:number;
  featureCount?:number; missingInputs?:number; duplicates?:number; minorityRatio?:number;
  active?:boolean; hasMetric?:boolean; comparisonReason?:string;
}
export const helpContent:Record<HelpId,{priority:number;field:string;lesson?:string;vi:string;en:string}>={
  target:{priority:0,field:'csv-target',lesson:'data',vi:'Nhãn là điều bạn muốn dự đoán. Hãy chọn cột có đáp án ở mọi dòng. Trong CSV mẫu, đó là kết_quả ở cột thứ hai.',en:'The target is what you want to predict. Choose a column with an answer in every row. In the sample CSV, it is kết_quả in the second column.'},
  features:{priority:1,field:'csv-features',lesson:'data',vi:'Đặc trưng là thông tin mô hình dùng để dự đoán nhãn. Cần ít nhất một cột ngoài nhãn. Danh sách rỗng trong cấu hình có nghĩa dùng mọi cột ngoài nhãn.',en:'Features are the inputs used to predict the target. Keep at least one other column. An empty configured list means all columns except the target.'},
  'missing-inputs':{priority:3,field:'csv-features',lesson:'data',vi:'Đây là ô đầu vào trống. Bước điền thiếu của pipeline xử lý các ô này, còn nhãn trống phải được sửa trước khi huấn luyện.',en:'These are missing input values. The pipeline imputation step handles them. Missing targets must be fixed before training.'},
  duplicates:{priority:2,field:'csv-features',lesson:'validation',vi:'Các dòng trùng đặc trưng ở nhiều tập có thể làm điểm cao giả. Kiểm tra dữ liệu trùng và cách chia tập trước khi so sánh.',en:'Repeated feature rows across splits can inflate scores. Inspect duplicates and splitting before comparing results.'},
  imbalance:{priority:4,field:'csv-target',lesson:'classifiers',vi:'Accuracy có thể bỏ qua lớp ít gặp. Hãy xem phân bố lớp và macro-F1 trước khi kết luận.',en:'Accuracy can overlook rare classes. Inspect the class distribution and macro-F1 before drawing conclusions.'},
  waiting:{priority:5,field:'training-log',vi:'Một mô hình bảng có thể chỉ có điểm sau khi fit xong. Chưa có điểm không có nghĩa đã lỗi. Xem trạng thái và nhật ký đúng lượt.',en:'A tabular model may report scores only after fitting. No score yet does not mean failure. Check this run’s state and log.'},
  comparison:{priority:2,field:'comparison-help',lesson:'validation',vi:'Chỉ đối chiếu trực tiếp khi dữ liệu, nhãn và cách chia tập khớp nhau. Accuracy cao hơn thường tốt hơn, RMSE thấp hơn thường tốt hơn. Điểm validation dùng để chọn cấu hình, test để đánh giá cuối.',en:'Compare directly only when data, targets and splits match. Higher accuracy and lower RMSE are usually better. Validation supports selection. Test is for the final assessment.'},
  backup:{priority:5,field:'backup-help',vi:'Gói mô hình phục vụ dự đoán. Bản sao lưu toàn kho giữ dự án và lịch sử. Để chuyển máy, tải bản sao lưu cùng mã SHA-256 và lưu mã riêng.',en:'A model export supports prediction. A workspace backup preserves projects and history. To move machines, save the backup and keep its SHA-256 separately.'},
};
export function helpSuggestions(facts:HelpFacts):HelpId[]{
  const ids:HelpId[]=[];
  if(facts.screen==='data'&&!facts.loading){
    if(facts.targetExists===false||(facts.targetMissing??0)>0)ids.push('target');
    if(facts.featureCount===0)ids.push('features');
    if((facts.missingInputs??0)>0)ids.push('missing-inputs');
    if((facts.duplicates??0)>0)ids.push('duplicates');
    if(facts.task==='classification'&&facts.minorityRatio!==undefined&&facts.minorityRatio<.2)ids.push('imbalance');
  }
  if(facts.screen==='training'&&facts.active===true&&facts.hasMetric===false)ids.push('waiting');
  if(facts.screen==='evaluation'&&facts.comparisonReason)ids.push('comparison');
  if(facts.screen==='setup')ids.push('backup');
  return ids.sort((a,b)=>helpContent[a].priority-helpContent[b].priority);
}
