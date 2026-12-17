import React, { useEffect, useState } from 'react';
import { ExternalLink, Check, BookOpen, Play, WifiOff, Globe } from 'lucide-react';
import { getLanguage, t } from './i18n';
import type { Curriculum, CurriculumLesson, LearningProgressMap, LessonProgress } from './types';

type Props = {
  curriculum: Curriculum | null;
  progress: LearningProgressMap;
  path: string;
  setPath: (next: string) => void;
  onProgress: (id: string, value: LessonProgress) => void;
  onCheck?: (action: string) => void;
  onOpen: (action: string) => void;
};

type LessonTextKey = 'title' | 'goal' | 'requirements' | 'question' | 'answer' | 'exercise';
type LessonListKey = 'steps' | 'choices';

export function LearningStudio({
  curriculum,
  progress,
  path,
  setPath,
  onProgress,
  onOpen,
  onCheck,
}: Props) {
  const [answers, setAnswers] = useState<Record<string, number>>({});
  const en = getLanguage() === 'en';
  const txt = (vi: string, english: string) => (en ? english : vi);

  useEffect(() => {
    setAnswers((prev) => {
      const next = { ...prev };
      for (const [id, entry] of Object.entries(progress || {})) {
        if (typeof entry?.quiz_answer === 'number' && next[id] === undefined) {
          next[id] = entry.quiz_answer;
        }
      }
      return next;
    });
  }, [progress]);

  const lessons: CurriculumLesson[] = curriculum?.lessons || [];
  const visible = path === 'all' ? lessons : lessons.filter((l) => l.id === path);
  const done = lessons.filter((l) => progress[l.id]?.completed).length;
  const text = (l: CurriculumLesson, key: LessonTextKey): string => {
    const enValue = l[`${key}_en`];
    return (en && enValue) || l[key] || '';
  };
  const list = (l: CurriculumLesson, key: LessonListKey): string[] => {
    const enValue = l[`${key}_en`];
    return (en && enValue) || l[key] || [];
  };

  return (
    <div className="content">
      <div className="page-heading">
        <div>
          <div className="eyebrow">LAILA ACADEMY</div>
          <h1>{t('Học cùng LAILA')}</h1>
          <p className="subtitle">
            {en
              ? 'Practice on your own projects. Each lesson links to the original course for further study.'
              : 'Thực hành trên dự án của bạn và tìm hiểu thêm qua khóa học gốc của từng bài.'}
          </p>
        </div>
        <BookOpen size={32} />
      </div>

      <div className="learning-layout">
        <aside className="card learning-paths">
          <div>
            <strong>{t('Lộ trình học')}</strong>
            <p>
              {done} / {lessons.length} {t('bài đã hoàn thành')}
            </p>
            <div className="lesson-progress">
              <span style={{ width: `${(100 * done) / Math.max(1, lessons.length)}%` }} />
            </div>
          </div>

          <select
            className="lesson-selector"
            aria-label={en ? 'Choose a lesson' : 'Chọn bài học'}
            value={path}
            onChange={(event) => setPath(event.target.value)}
          >
            <option value="all">{t('Tất cả bài học')}</option>
            {lessons.map((lesson) => (
              <option key={lesson.id} value={lesson.id}>
                {progress[lesson.id]?.completed ? '✓ ' : ''}
                {text(lesson, 'title')}
              </option>
            ))}
          </select>

          <button className={path === 'all' ? 'selected' : ''} onClick={() => setPath('all')}>
            {t('Tất cả bài học')}
          </button>
          {lessons.map((l) => (
            <button
              key={l.id}
              className={path === l.id ? 'selected' : ''}
              onClick={() => setPath(l.id)}
            >
              <span>{text(l, 'title')}</span>
              {progress[l.id]?.completed && <Check size={15} />}
            </button>
          ))}
        </aside>

        <div>
          {visible.map((l, index) => {
            const chosen = answers[l.id];
            const isCorrect = chosen === l.correct;
            const completed = !!progress[l.id]?.completed;
            const reqText = text(l, 'requirements');
            return (
              <details
                className="card lesson-card"
                key={l.id}
                open={visible.length === 1 || index === 0}
              >
                <summary>
                  <span className="demo-symbol">
                    {completed ? (
                      <Check size={18} />
                    ) : (
                      String(lessons.indexOf(l) + 1).padStart(2, '0')
                    )}
                  </span>
                  <span>{text(l, 'title')}</span>
                  <span className={'pill ' + (l.offline_ready ? 'mint' : 'amber')}>
                    {l.offline_ready ? (
                      <>
                        <WifiOff size={12} />
                        {txt('Thực hành offline', 'Offline ready')}
                      </>
                    ) : (
                      txt('Cần PyTorch / dữ liệu', 'Needs PyTorch / assets')
                    )}
                  </span>
                </summary>

                <div className="lesson-body">
                  <p>{text(l, 'goal')}</p>
                  {reqText && <p className="fine">{reqText}</p>}

                  <div className="course-source">
                    <strong>
                      <Globe size={13} /> {t('Nguồn khóa học')}: {l.source.title} (
                      {txt('tài liệu ngoài · cần mạng', 'external · online')})
                    </strong>
                    <p>
                      {t(
                        'Bài thực hành và giải thích bên dưới do LAILA biên soạn; tài liệu gốc thuộc tác giả khóa học.',
                      )}
                    </p>
                    <a href={l.source.url} target="_blank" rel="noreferrer">
                      {t('Mở học phần gốc')} <ExternalLink size={13} />
                    </a>
                  </div>

                  <h3>{t('Thực hành từng bước')}</h3>
                  <ol>
                    {list(l, 'steps').map((s) => (
                      <li key={s}>{s}</li>
                    ))}
                  </ol>
                  <button className="primary" onClick={() => onOpen(l.template)}>
                    <Play size={14} />
                    {t('Mở bài thực hành')}
                  </button>

                  {onCheck&&<button className="secondary" onClick={()=>onCheck(l.template)}>
                    {txt('Kiểm tra trước khi ngắt mạng','Check before going offline')}
                  </button>}
                  <h3>{text(l, 'question')}</h3>
                  {list(l, 'choices').map((choice, i) => (
                    <button
                      className="quiz-choice"
                      key={i}
                      aria-pressed={chosen === i}
                      onClick={() => setAnswers((a) => ({ ...a, [l.id]: i }))}
                    >
                      {choice}
                    </button>
                  ))}

                  {chosen !== undefined && (
                    <p role="status" className={isCorrect ? 'success-text' : 'error-text'}>
                      {isCorrect
                        ? `${t('Chính xác.')} ${text(l, 'answer')}`
                        : `${t('Hãy thử lại.')} ${txt(
                            'Xem lại các bước thực hành ở trên rồi chọn đáp án phù hợp.',
                            'Review the practice steps above and choose another answer.',
                          )}`}
                    </p>
                  )}

                  <details>
                    <summary>Python · Code Bridge</summary>
                    <pre>{l.code}</pre>
                  </details>
                  <p>{text(l, 'exercise')}</p>

                  <label className="check">
                    <input
                      type="checkbox"
                      checked={completed}
                      disabled={!completed && !isCorrect}
                      onChange={(e) =>
                        onProgress(l.id, {
                          completed: e.target.checked,
                          quiz_answer: chosen ?? l.correct,
                        })
                      }
                    />
                    {t('Tôi đã thực hành và hiểu bài này')}
                  </label>
                  {!completed && !isCorrect && (
                    <p className="fine">
                      {txt(
                        'Trả lời đúng câu hỏi ở trên để bật ô đánh dấu hoàn thành.',
                        'Answer the quiz correctly above to enable lesson completion.',
                      )}
                    </p>
                  )}
                </div>
              </details>
            );
          })}
        </div>
      </div>
    </div>
  );
}
