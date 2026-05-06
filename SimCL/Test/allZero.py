
class Main:
    def allZero(self, nums):
        for i in nums:
            if i != 0:
                return False
        # 增加功能：如果所有元素都为零且数组长度大于1，返回 True
        if len(nums) > 1 and all(i == 0 for i in nums):
            return True
        return True
