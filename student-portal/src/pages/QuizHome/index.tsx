import { useEffect, useState } from "react";
import { Text, View } from "@tarojs/components";
import AppPage from "@/components/AppPage";
import StudentTabBar from "@/components/StudentTabBar";
import Toast from "@/components/Toast";
import { fetchStudentQuizHome, type StudentQuizHome } from "@/api/quiz";
import { maskPhoneNumber } from "@/utils/phone";
import { showToast } from "@/utils/platform";

/** Render first-stage quiz home with real rights and statistics. */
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

  function unavailable(message: string) {
    setToast(message);
    showToast(message);
  }

  return (
    <AppPage className="quiz-page" showBack={false} title="题库">
      <Toast message={toast} />
      <View className="quiz-shell">
        <View className="quiz-hero">
          <Text className="quiz-eyebrow">题库练习</Text>
          <Text className="quiz-title">{payload?.bank?.bankName || "我的题库"}</Text>
          <Text className="quiz-desc">
            {payload?.displayName || "学员"} · {maskPhoneNumber(payload?.student.phone || "") || "-"} · {payload?.selectedArchive?.certificateName || "当前身份"}
          </Text>
          <View className="quiz-stat-row">
            <View className="quiz-stat">
              <Text className="quiz-stat-value">{payload?.stats.questionCount || 0}</Text>
              <Text className="quiz-stat-label">题量</Text>
            </View>
            <View className="quiz-stat">
              <Text className="quiz-stat-value">{payload?.stats.answeredCount || 0}</Text>
              <Text className="quiz-stat-label">已刷</Text>
            </View>
            <View className="quiz-stat">
              <Text className="quiz-stat-value">{payload?.stats.averageAccuracy || 0}%</Text>
              <Text className="quiz-stat-label">正确率</Text>
            </View>
          </View>
        </View>

        <View className="quiz-content">
          {loading ? <View className="student-empty">题库加载中...</View> : null}
          {!loading && error ? <View className="student-empty error">{error}</View> : null}
          {!loading && !error && !payload?.rights.hasQuizRight ? (
            <View className="student-empty">
              <Text className="student-empty-title">暂无题库权益</Text>
              <Text className="student-empty-desc">{payload?.rights.emptyReason || "当前服务暂未开通题库权益"}</Text>
            </View>
          ) : null}

          <View className="quiz-card">
            <View className="quiz-card-head">
              <Text className="quiz-card-title">今日建议</Text>
              <Text className="quiz-card-tag">{payload?.rights.basicEnabled ? "基础题库" : "未开通"}</Text>
            </View>
            <Text className="quiz-card-desc">{payload?.todayPractice.summary || "暂无练习建议"}</Text>
          </View>

          <View className="quiz-grid">
            {(payload?.entries || []).map((entry) => (
              <View key={entry.code} className={`quiz-entry ${entry.enabled ? "" : "disabled"}`} onClick={() => unavailable(entry.message)}>
                <View className="quiz-entry-icon">
                  <Text className="iconfont icon-tiku" />
                </View>
                <Text className="quiz-entry-title">{entry.title}</Text>
                <Text className="quiz-entry-desc">{entry.desc}</Text>
              </View>
            ))}
            <View className="quiz-entry disabled" onClick={() => unavailable("理论模考后端规则未确认，本阶段暂不开放")}>
              <View className="quiz-entry-icon gray">
                <Text className="iconfont icon-kaoshi" />
              </View>
              <Text className="quiz-entry-title">理论模考</Text>
              <Text className="quiz-entry-desc">暂未开放</Text>
            </View>
          </View>

          <View className="quiz-card">
            <Text className="quiz-card-title">学习统计</Text>
            <View className="quiz-list-row">
              <Text className="quiz-list-label">待重练错题</Text>
              <Text className="quiz-list-value">{payload?.stats.wrongTodoCount || 0} 道</Text>
            </View>
            <View className="quiz-list-row">
              <Text className="quiz-list-label">收藏题</Text>
              <Text className="quiz-list-value">{payload?.stats.favoriteCount || 0} 道</Text>
            </View>
            <View className="quiz-list-row">
              <Text className="quiz-list-label">冲刺题库</Text>
              <Text className="quiz-list-value">{payload?.rights.sprintEnabled ? "已开放" : "暂未开放"}</Text>
            </View>
          </View>
        </View>
      </View>
      <StudentTabBar active="quiz" />
    </AppPage>
  );
}

export default QuizHomePage;
