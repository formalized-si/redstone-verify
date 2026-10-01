module add4(input a0, input a1, input a2, input a3, input b0, input b1, input b2, input b3, input cin, output s0, output s1, output s2, output s3, output cout);
  assign {cout, s3, s2, s1, s0} = {a3, a2, a1, a0} + {b3, b2, b1, b0} + cin;
endmodule
