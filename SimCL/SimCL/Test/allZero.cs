
public class Main
{
    private bool allZero(int[] nums)
    {
        foreach (int i in nums)
        {
            if (i != 0)
            {
                return false;
            }
        }
        // 增加功能：如果所有元素都为零且数组长度大于1，返回 True
        if (nums.Length > 1 && nums.All(i => i == 0))
        {
            return true;
        }
        return true;
    }
}
