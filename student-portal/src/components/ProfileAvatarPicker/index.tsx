import { useEffect, useState } from "react";
import { Image, Text, View } from "@tarojs/components";
import Taro from "@tarojs/taro";
import { uploadFileToQiniu, type LocalUploadFile } from "@/api/storage";
import { resolveFileAssetUrl } from "@/utils/fileAsset";
import { previewImage, showToast } from "@/utils/platform";

type ProfileAvatarPickerProps = {
  avatar?: string | null;
  name: string;
  onChange: (avatar: string | null) => void;
};

async function chooseAvatar(): Promise<LocalUploadFile> {
  const result = await Taro.chooseImage({
    count: 1,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
  });
  const temp = (result.tempFiles?.[0] || {}) as { path?: string; tempFilePath?: string; size?: number; type?: string; originalFileObj?: File };
  const path = temp.path || temp.tempFilePath || result.tempFilePaths?.[0];
  if (!path) throw new Error("未获取到图片本地路径");
  return {
    path,
    name: temp.originalFileObj?.name || "avatar.jpg",
    size: temp.size,
    type: temp.type || temp.originalFileObj?.type || "image/*",
  };
}

/** Render one avatar picker tile with Qiniu upload support. */
function ProfileAvatarPicker({ avatar, name, onChange }: ProfileAvatarPickerProps) {
  const [displayUrl, setDisplayUrl] = useState("");

  useEffect(() => {
    let mounted = true;
    resolveFileAssetUrl(avatar ? { key: avatar, name, visibility: "PRIVATE" } : null)
      .then((url) => {
        if (mounted) setDisplayUrl(url);
      })
      .catch(() => {
        if (mounted) setDisplayUrl("");
      });
    return () => {
      mounted = false;
    };
  }, [avatar, name]);

  async function handleChoose() {
    try {
      const localFile = await chooseAvatar();
      const uploaded = await uploadFileToQiniu(localFile, "avatar");
      onChange(uploaded.key);
    } catch (error) {
      if (String((error as { errMsg?: string })?.errMsg || "").includes("cancel")) return;
      showToast(error instanceof Error ? error.message : "头像上传失败");
    }
  }

  return (
    <View className="profile-avatar-picker" onClick={() => void handleChoose()}>
      {avatar ? (
        <Image
          className="profile-avatar-image"
          src={displayUrl || avatar}
          mode="aspectFill"
          onClick={(event) => {
            event.stopPropagation();
            previewImage(displayUrl || avatar || "");
          }}
        />
      ) : (
        <View className="profile-avatar-placeholder">
          <Text className="iconfont icon-yonghu profile-avatar-placeholder-icon" />
        </View>
      )}
      <Text className="profile-avatar-action">{avatar ? "更换头像" : "上传头像"}</Text>
    </View>
  );
}

export default ProfileAvatarPicker;
