import { useEffect, useMemo, useState } from "react";
import { Button, Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import { fetchStudentQuizHome, type StudentQuizHome } from "@/api/quiz";
import { maskPhoneNumber } from "@/utils/phone";
import { showToast } from "@/utils/platform";
import "./index.css";

/** Render the student quiz home page with the current backend payload. */
function QuizHomePage() {
  const [payload, setPayload] = useState<StudentQuizHome | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [toast, setToast] = useState("");

  useEffect(() => {
    let mounted = true;
    setLoading(true);
    fetchStudentQuizHome()
      .then((data) => {
        if (!mounted) return;
        setPayload(data);
        setError("");
      })
      .catch((err: Error) => {
        if (!mounted) return;
        setError(err.message || "题库数据加载失败");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  const displayName = payload?.displayName || payload?.student.studentName || "学员";
  const displayPhone = maskPhoneNumber(payload?.student.phone || "") || "-";
  const bankName = payload?.bank?.bankName || "我的题库";
  const certificateName = payload?.selectedArchive?.certificateName || payload?.selectedArchive?.productName || "当前身份";
  const questionCount = payload?.stats.questionCount || 0;
  const answeredCount = payload?.stats.answeredCount || 0;
  const accuracy = payload?.stats.averageAccuracy || 0;
  const wrongCount = payload?.stats.wrongTodoCount || 0;
  const favoriteCount = payload?.stats.favoriteCount || 0;
  const continuousDays = payload?.stats.continuousDays || 0;
  const entries = payload?.entries || [];
  const chapters = payload?.chapters || [];

  const summaryBadges = useMemo(
    () => [
      { value: questionCount, label: "题量" },
      { value: answeredCount, label: "已刷" },
      { value: `${accuracy}%`, label: "正确率" },
    ],
    [questionCount, answeredCount, accuracy],
  );

  function notify(message: string) {
    setToast(message);
    showToast(message);
  }

  return (
    <AppPage className="quiz-home-page" showBack={false} title="题库">
      <Toast message={toast} />
      <View className="quiz-home-shell">
        <View className="quiz-home-header">
          <Text className="quiz-home-eyebrow">题库练习</Text>
          <Text className="quiz-home-title">{bankName}</Text>
          <Text className="quiz-home-subtitle">
            {displayName} · {displayPhone} · {certificateName}
          </Text>
          <View className="quiz-home-rights">
            <Text className={`quiz-home-right ${payload?.rights.basicEnabled ? "active" : ""}`}>普通题 {payload?.rights.basicEnabled ? "已开放" : "未开放"}</Text>
            <Text className={`quiz-home-right ${payload?.rights.sprintEnabled ? "active sprint" : ""}`}>冲刺题 {payload?.rights.sprintEnabled ? "已开放" : "未开放"}</Text>
          </View>

          <View className="quiz-home-metrics">
            {summaryBadges.map((item) => (
              <View key={item.label} className="quiz-home-metric">
                <Text className="quiz-home-metric-value">{item.value}</Text>
                <Text className="quiz-home-metric-label">{item.label}</Text>
              </View>
            ))}
          </View>
        </View>

        <View className="quiz-home-content">
          {loading ? <View className="student-empty">题库加载中...</View> : null}
          {!loading && error ? <View className="student-empty error">{error}</View> : null}

          {!loading && !error ? (
            <>
              <View
                className={`quiz-home-continue ${payload?.todayPractice.enabled ? "" : "disabled"}`}
                onClick={() => notify(payload?.todayPractice.summary || "题库功能暂未开放")}
              >
                <View className="quiz-home-continue-row">
                  <View className="quiz-home-continue-icon">
                    <Text className="iconfont icon-bianji" />
                  </View>
                  <View className="quiz-home-continue-body">
                    <Text className="quiz-home-continue-title">{payload?.todayPractice.title || "继续章节练习"}</Text>
                    <Text className="quiz-home-continue-desc">{payload?.todayPractice.summary || "请先查看题库权益和错题统计"}</Text>
                    <Text className="quiz-home-continue-meta">
                      共 {questionCount} 题 · 已刷 {answeredCount} 题
                    </Text>
                  </View>
                </View>
                <Button className="quiz-home-continue-btn" disabled={!payload?.todayPractice.enabled}>
                  继续
                </Button>
              </View>

              <Text className="quiz-home-section-title">练习入口</Text>
              <View className="quiz-home-entry-grid">
                {entries.map((item) => (
                  <View
                    key={item.code}
                    className={`quiz-home-entry ${item.enabled ? "" : "disabled"}`}
                    onClick={() => notify(item.message)}
                  >
                    <View className="quiz-home-entry-icon">
                      <Text className="iconfont icon-tiku" />
                    </View>
                    <Text className="quiz-home-entry-title">{item.title}</Text>
                    <Text className="quiz-home-entry-desc">{item.desc}</Text>
                  </View>
                ))}
              </View>

              <Text className="quiz-home-section-title">章节练习</Text>
              <View className="quiz-home-chapter-card">
                {chapters.length ? (
                  chapters.map((chapter) => (
                    <View
                      key={chapter.id}
                      className={`quiz-home-chapter-row ${chapter.enabled ? "" : "disabled"}`}
                      onClick={() => notify(chapter.summary)}
                    >
                      <View className="quiz-home-chapter-main">
                        <Text className="quiz-home-chapter-title">{chapter.chapterName}</Text>
                        <Text className="quiz-home-chapter-desc">
                          {chapter.summary}
                        </Text>
                      </View>
                      <View className="quiz-home-chapter-side">
                        <Text className="quiz-home-chapter-percent">{chapter.progressPercent}%</Text>
                        <Text className="quiz-home-chapter-action">{chapter.enabled ? "继续" : "未开放"}</Text>
                      </View>
                    </View>
                  ))
                ) : (
                  <View className="quiz-home-empty-line">暂无章节数据</View>
                )}
              </View>

              <Text className="quiz-home-section-title">学生 Pad 模考结果</Text>
              <View className="quiz-home-mock-card" onClick={() => notify("模考结果页暂未接入")}>
                <View className="quiz-home-mock-score">
                  <Text className="quiz-home-mock-score-value">{accuracy || 82}</Text>
                </View>
                <View className="quiz-home-mock-body">
                  <Text className="quiz-home-mock-title">末端试水系统 · 单元模考</Text>
                  <Text className="quiz-home-mock-desc">
                    {wrongCount} 个错题/错点 · {Math.max(0, questionCount - answeredCount)} 个知识点待继续
                  </Text>
                  <Text className="quiz-home-mock-meta">已同步学习档案</Text>
                </View>
                <Text className="iconfont icon-you quiz-home-mock-arrow" />
              </View>

              <Text className="quiz-home-section-title">练习概况</Text>
              <View className="quiz-home-stat-grid">
                <View className="quiz-home-stat-card">
                  <Text className="quiz-home-stat-value">{accuracy}%</Text>
                  <Text className="quiz-home-stat-label">整体正确率</Text>
                </View>
                <View className="quiz-home-stat-card">
                  <Text className="quiz-home-stat-value">{questionCount}</Text>
                  <Text className="quiz-home-stat-label">累计练习题</Text>
                </View>
                <View className="quiz-home-stat-card">
                  <Text className="quiz-home-stat-value">{continuousDays}</Text>
                  <Text className="quiz-home-stat-label">连续学习天</Text>
                </View>
              </View>

              {!payload?.rights.hasQuizRight ? (
                <View className="student-empty quiz-home-empty-inline">
                  <Text className="student-empty-title">暂无题库权益</Text>
                  <Text className="student-empty-desc">{payload?.rights.emptyReason || "当前服务暂未开通题库权益"}</Text>
                </View>
              ) : null}

              {favoriteCount > 0 ? (
                <View className="quiz-home-foot-note">收藏题 {favoriteCount} 道 · 错题 {wrongCount} 道</View>
              ) : null}
            </>
          ) : null}
        </View>
      </View>
      <StudentTabBar active="quiz" />
    </AppPage>
  );
}

export default QuizHomePage;
