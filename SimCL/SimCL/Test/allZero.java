public class Main{
private boolean allZero(int[] nums)
{
    for (int i : nums) {
        if (i != 0) {
            return false;
        }
    }
    return true;
}
}